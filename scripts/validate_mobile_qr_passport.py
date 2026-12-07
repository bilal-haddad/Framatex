"""Recette visuelle Chromium isolée du passeport QR (390 et 430 px).

Le backend et les habilitations sont vérifiés par les tests API. Cette recette
rend le composant avec un contrat API représentatif afin de détecter les
débordements et régressions d'interaction mobile sans utiliser de données réelles.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "mobile-qr-passport"
LAUNCH_ID = "11111111-2222-3333-4444-555555555555"

PAYLOAD = {
    "sheet": {
        "labels": {"order_ref": "N° commande", "name": "Lancement", "client_name": "Client", "article": "Référence article", "quantity": "Quantité", "due_date": "Échéance"},
        "values": {"order_ref": "FR-QR-2026-001", "name": "Costume de recette", "client_name": "Atlas Textile", "article": "ATX-42", "quantity": 1800, "due_date": "2026-12-20", "client_account": {"client_code": "CL-001", "raison_sociale": "Atlas Textile"}},
    },
    "partners": [{"type": "Fournisseur", "name": "Filature Atlas", "reference": "FOU-008"}, {"type": "Atelier", "name": "Atelier Casablanca", "reference": "ATL-014"}],
    "folders": [
        {"slug": "jaune", "label": "Technique", "can_read": True, "documents": 3, "completion": {"label": "3/4 documents"}, "pending_validation": 1, "alerts": 0},
        {"slug": "rose", "label": "Réception", "can_read": True, "documents": 1, "completion": {"label": "1/2 documents"}, "pending_validation": 0, "alerts": 1},
        {"slug": "bleu", "label": "Douane", "can_read": False},
        {"slug": "vert", "label": "Facturation", "can_read": True, "documents": 2, "completion": {"label": "2/2 documents"}, "pending_validation": 0, "alerts": 0},
    ],
    "completion": {"label": "6/8 exigences documentaires"},
    "missing_documents": [{"folder": "Technique", "title": "Fiche d'emploi"}],
    "pending_validation": [{"folder": "Technique", "title": "Bon de commande"}],
    "alerts": [{"folder": "Réception", "title": "Écart de quantité à vérifier"}],
    "related_launches": [{"name": "FR-QR-2026-001 · Lancement B"}],
    "last_modified": "2026-12-07T12:00:00Z",
    "full_folder_url": "#/launch/11111111-2222-3333-4444-555555555555",
    "notice": "Les informations affichées respectent vos habilitations.",
}


def main() -> None:
    from playwright.sync_api import expect, sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    browser_path = shutil.which("chromium") or shutil.which("google-chrome")
    if not browser_path:
        raise RuntimeError("Chromium est requis pour cette recette")
    results = {"component": "mobile-qr-order-passport", "viewports": [], "errors": []}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True, args=["--no-sandbox"])
        try:
            for width in (390, 430):
                page = browser.new_page(viewport={"width": width, "height": 844})
                page.on("pageerror", lambda error: results["errors"].append(str(error)))
                page.route("**/assets/brand/logo-framatex-plaque-240.webp", lambda route: route.fulfill(path=str(ROOT / "static" / "brand" / "logo-framatex-plaque-240.webp")))
                page.set_content('<base href="http://passport.local/"><div id="app"></div>')
                page.add_style_tag(path=str(ROOT / "static" / "styles.css"))
                page.evaluate("""payload => {
                    window.app = document.querySelector('#app');
                    window.state = {};
                    window.e = value => String(value ?? '').replace(/[&<>\"']/g, character => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[character]));
                    window.niceDate = value => new Date(value).toLocaleString('fr-FR');
                    window.mount = html => { window.app.innerHTML = html; };
                    window.api = async () => payload;
                    window.openLaunch = () => { window.__opened = true; };
                }""", PAYLOAD)
                page.add_script_tag(path=str(ROOT / "static" / "paper.js"))
                page.evaluate("id => paperOrderPassport(id)", LAUNCH_ID)
                expect(page.locator(".mobile-passport")).to_be_visible()
                expect(page.locator(".passport-hero h1")).to_have_text("FR-QR-2026-001")
                expect(page.get_by_text("Accès non autorisé")).to_be_visible()
                page.locator("#passport-refresh").click()
                expect(page.locator(".passport-card")).to_have_count(5)
                dimensions = page.evaluate("({ width: document.documentElement.scrollWidth, viewport: innerWidth })")
                if dimensions["width"] > width + 1:
                    raise AssertionError(f"débordement horizontal à {width}px: {dimensions}")
                path = OUT / f"passport-{width}.png"
                page.screenshot(path=str(path), full_page=True, animations="disabled")
                results["viewports"].append({"width": width, "screenshot": path.name, "horizontal_overflow": False})
                page.close()
        finally:
            browser.close()
    if results["errors"]:
        raise RuntimeError("Erreurs JavaScript: " + "; ".join(results["errors"]))
    (OUT / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Recette QR mobile OK: {', '.join(item['screenshot'] for item in results['viewports'])}")


if __name__ == "__main__":
    main()
