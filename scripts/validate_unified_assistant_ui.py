"""Recette Chromium du chatbot métier unifié et de l'assistant de navigation."""
from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from demo_full_platform import Browser, internal_login
from qa_platform_review import QA, platform_server, write_report
from windows_runtime import browser_executable


def submit(page, question: str):
    before = page.locator("#assistant-thread .assistant-msg-bot").count()
    page.fill("#assistant-question", question)
    page.click("#assistant-form button[type=submit]")
    expect(page.locator("#assistant-thread .assistant-msg-bot")).to_have_count(before + 1, timeout=20000)
    return page.locator("#assistant-thread .assistant-msg-bot").last


def run(qa, browser, server, captures):
    from app.core import SessionLocal
    from app.email_models import OutgoingEmail
    from app.seed_operations_demo import SCENARIOS

    with SessionLocal() as db:
        db.add(OutgoingEmail(idempotency_key="assistant-ui-email", status="accepted_smtp",
            origin="automation", mode="simulation", from_address="noreply@example.test",
            to_json='["client@example.test"]', subject="Confirmation chatbot fictive",
            text_body="Message fictif", html_body="<p>Message fictif</p>", launch_id=server.ids["B"]))
        db.commit()

    view = Browser(browser, server.base, 1440, captures)
    page = view.page
    try:
        internal_login(view, "recette@framatex.test", server.password)
        page.locator('.sidebar [data-view="chatbot"]').click()
        expect(page.locator("h1")).to_have_text("Chatbot métier")
        answer = submit(page, "Liste les commandes consultables")
        expect(answer).to_contain_text(SCENARIOS["B"][0])
        qa.check("Assistant Chromium", "Chatbot métier : liste fondée sur les commandes consultables", True)

        answer = submit(page, f"Quels emails ont été envoyés pour la commande {SCENARIOS['B'][0]} ?")
        expect(answer).to_contain_text("Confirmation chatbot fictive")
        expect(answer).to_contain_text("réception non prouvée")
        expect(answer.locator('[data-assistant-source]')).to_have_count(1)
        page.screenshot(path=str(captures / "1440-chatbot-emails.png"), full_page=True)
        qa.check("Assistant Chromium", "Historique email autorisé, cité et qualifié sans prétendre à la réception", True)

        page.locator('.sidebar [data-view="assistant"]').click()
        expect(page.locator("h1")).to_have_text("Assistant de prise en main")
        answer = submit(page, "Où déposer une facture ?")
        expect(answer).to_contain_text("sous-dossier vert")
        qa.check("Assistant Chromium", "Assistant de navigation distinct du chatbot métier", True)
        qa.check("Assistant Chromium", "Aucune erreur JavaScript bloquante", not view.errors, view.errors[:3])
    finally:
        view.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/unified-assistant-ui"))
    output = parser.parse_args().output.resolve()
    captures = output / "captures"; captures.mkdir(parents=True, exist_ok=True)
    qa = QA()
    with platform_server(qa) as server:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=browser_executable(), headless=True)
            try:
                run(qa, browser, server, captures)
            finally:
                browser.close()
    raise SystemExit(write_report(qa, output, "assistant-results.json"))


if __name__ == "__main__":
    main()
