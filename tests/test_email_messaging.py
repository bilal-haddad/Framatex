"""Messagerie : sécurité, idempotence, outbox et automatisations simulées."""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core import SessionLocal, hash_password
from app.client_models import ClientAccount
from app.email_models import EmailAutomationRule, EmailDeliveryAttempt, OutgoingEmail
from app.email_service import create_message
from app.email_worker import run_once
from app.main import app
from app.models import Role, User

H = {"X-Framatex-Request": "1"}
PASSWORD = "EmailRecipePassword2026!"


@pytest.fixture(scope="module")
def actors():
    suffix = uuid.uuid4().hex[:10]
    os.environ["FRAMATEX_EMAIL_MODE"] = "simulation"
    os.environ["FRAMATEX_EMAIL_AUTOMATION_ENABLED"] = "0"
    os.environ["FRAMATEX_EMAIL_WORKER_ENABLED"] = "1"
    os.environ["FRAMATEX_SMTP_PASSWORD"] = "test-secret-never-returned"
    with TestClient(app) as admin, TestClient(app) as worker:
        with SessionLocal() as db:
            role = db.scalar(select(Role).where(Role.name == "Administrateur")) or Role(name="Administrateur")
            owner = User(name="Admin email", email=f"email-admin-{suffix}@example.test",
                         password_hash=hash_password(PASSWORD), roles=[role])
            other = User(name="Sans droit email", email=f"email-worker-{suffix}@example.test",
                         password_hash=hash_password(PASSWORD))
            db.add_all([owner, other]); db.commit()
        assert admin.post("/api/auth/login", headers=H, json={"email": owner.email, "password": PASSWORD}).status_code == 200
        assert worker.post("/api/auth/login", headers=H, json={"email": other.email, "password": PASSWORD}).status_code == 200
        yield admin, worker, suffix
    os.environ.pop("FRAMATEX_SMTP_PASSWORD", None)


def payload(suffix, send=False):
    return {"to": [f"recipient-{suffix}@example.test"], "cc": [], "bcc": [], "client_ids": [],
            "user_ids": [], "subject": "Essai transactionnel", "body": "Message fictif sans envoi réseau.",
            "signature": "FRAMATEX", "launch_id": None, "client_id": None,
            "attachment_version_ids": [], "send": send}


def test_admin_only_and_secret_never_exposed(actors):
    admin, worker, _ = actors
    assert worker.get("/api/email/messages").status_code == 403
    config = admin.get("/api/email/config")
    assert config.status_code == 200
    body = config.text
    assert "test-secret-never-returned" not in body
    assert config.json()["password_configured"] is True
    assert config.json()["mode"] == "simulation"


def test_draft_update_queue_and_worker_simulation(actors):
    admin, _, suffix = actors
    key = "email-api-" + uuid.uuid4().hex
    first = admin.post("/api/email/messages", headers={**H, "Idempotency-Key": key}, json=payload(suffix))
    duplicate = admin.post("/api/email/messages", headers={**H, "Idempotency-Key": key}, json=payload(suffix))
    assert first.status_code == duplicate.status_code == 201
    assert first.json()["id"] == duplicate.json()["id"]
    message_id = first.json()["id"]
    changed = payload(suffix); changed["subject"] = "Brouillon modifié"
    assert admin.patch(f"/api/email/messages/{message_id}", headers=H, json=changed).status_code == 200
    assert admin.post(f"/api/email/messages/{message_id}/send", headers=H).json()["status"] == "pending"
    assert run_once("pytest-worker") >= 1
    detail = admin.get(f"/api/email/messages/{message_id}").json()
    assert detail["status"] == "simulation"
    assert detail["accepted_at"]
    assert detail["attempts"][0]["outcome"] == "simulation"


def test_test_real_allowlist_blocks_unknown_recipient(actors, monkeypatch):
    admin, _, suffix = actors
    monkeypatch.setenv("FRAMATEX_EMAIL_MODE", "test_real")
    monkeypatch.setenv("FRAMATEX_EMAIL_ALLOWED_TEST_RECIPIENTS", "authorized@example.test")
    result = admin.post("/api/email/messages", headers=H, json=payload(suffix))
    assert result.status_code == 403
    allowed = payload(suffix); allowed["to"] = ["authorized@example.test"]
    assert admin.post("/api/email/messages", headers=H, json=allowed).status_code == 201


def test_automation_disabled_then_transactionally_queued_once(actors, monkeypatch):
    admin, _, suffix = actors
    registration = {"raison_sociale": "Client email " + suffix, "nom_contact": "Contact Test",
        "email": f"client-email-{suffix}@example.test", "telephone": "0600000000",
        "adresse": "Adresse fictive", "pays": "Maroc", "password": PASSWORD}
    before = admin.post("/api/client/register", headers=H, json=registration)
    assert before.status_code == 201
    with SessionLocal() as db:
        assert db.scalar(select(func.count(OutgoingEmail.id)).where(
            OutgoingEmail.event_key == before.json()["id"])) == 0
        rule = db.get(EmailAutomationRule, "client.registration_received")
        rule.enabled = True; db.commit()
    monkeypatch.setenv("FRAMATEX_EMAIL_AUTOMATION_ENABLED", "1")
    registration["email"] = f"client-email-enabled-{suffix}@example.test"
    registration["raison_sociale"] += " activé"
    result = admin.post("/api/client/register", headers=H, json=registration)
    assert result.status_code == 201
    client_id = result.json()["id"]
    with SessionLocal() as db:
        rows = db.scalars(select(OutgoingEmail).where(OutgoingEmail.event_key == client_id)).all()
        assert len(rows) == 1 and rows[0].origin == "automatic" and rows[0].status == "pending"


def test_two_workers_never_process_same_message(actors):
    admin, _, suffix = actors
    created = []
    for index in range(6):
        data = payload(suffix); data["subject"] += f" {index}"
        created.append(admin.post("/api/email/messages", headers=H, json={**data, "send": True}).json()["id"])
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run_once, ("concurrent-a", "concurrent-b")))
    with SessionLocal() as db:
        attempts = db.execute(select(EmailDeliveryAttempt.email_id, func.count()).where(
            EmailDeliveryAttempt.email_id.in_(created)).group_by(EmailDeliveryAttempt.email_id)).all()
        assert attempts and all(count == 1 for _, count in attempts)


def test_no_header_injection_or_duplicate_recipient(actors):
    admin, _, suffix = actors
    bad = payload(suffix); bad["subject"] = "Objet\nBcc: attacker@example.test"
    assert admin.post("/api/email/messages", headers=H, json=bad).status_code == 422
    duplicate = payload(suffix); duplicate["cc"] = duplicate["to"]
    assert admin.post("/api/email/messages", headers=H, json=duplicate).status_code == 422


def test_recipient_permission_is_rechecked_before_worker(actors):
    _, _, suffix = actors
    with SessionLocal() as db:
        recipient = User(name="Destinataire temporaire", email=f"revoked-{suffix}@example.test",
                         password_hash=hash_password(PASSWORD), active=True)
        db.add(recipient); db.flush()
        row = create_message(db, idempotency_key="revoked-" + uuid.uuid4().hex,
            to=[recipient.email], cc=[], bcc=[], subject="Affectation temporaire", text_body="Test",
            status="pending", origin="automatic", recipient_user_id=recipient.id)
        db.commit(); message_id = row.id
        recipient.active = False; db.commit()
    run_once("permission-recheck")
    with SessionLocal() as db:
        row = db.get(OutgoingEmail, message_id)
        assert row.status == "suspended" and row.last_error_code == "permission_revoked"


def test_plain_external_message_keeps_working_after_client_address_is_replaced(actors):
    _, _, suffix = actors
    with SessionLocal() as db:
        client = ClientAccount(client_code=f"EXT{suffix[:8]}", raison_sociale="Client associé",
            nom_contact="Contact", email=f"registered-{suffix}@example.test", telephone="0600000000",
            adresse="Adresse", pays="Maroc", password_hash="not-used", status="active")
        db.add(client); db.flush()
        row = create_message(db, idempotency_key="external-replaced-" + uuid.uuid4().hex,
            to=[f"external-{suffix}@example.test"], cc=[], bcc=[], subject="Contact simple",
            text_body="Aucun document confidentiel.", status="pending", client_id=client.id)
        db.commit(); message_id = row.id
    assert run_once("external-replaced-worker") >= 1
    with SessionLocal() as db:
        row = db.get(OutgoingEmail, message_id)
        assert row.status == "simulation"


def test_uncertain_message_requires_explicit_human_decision(actors):
    admin, _, suffix = actors
    with SessionLocal() as db:
        row = create_message(db, idempotency_key="uncertain-" + uuid.uuid4().hex,
            to=[f"uncertain-{suffix}@example.test"], cc=[], bcc=[], subject="Résultat incertain",
            text_body="Test", status="uncertain")
        db.commit(); message_id = row.id
    assert admin.post(f"/api/email/messages/{message_id}/retry", headers=H).status_code == 409
    confirmed = admin.post(f"/api/email/messages/{message_id}/retry?confirm_uncertain=true", headers=H)
    assert confirmed.status_code == 200 and confirmed.json()["status"] == "pending"
