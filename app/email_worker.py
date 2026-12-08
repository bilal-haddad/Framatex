"""Worker indépendant de la file email PostgreSQL.

Usage : ``python -m app.email_worker`` ou ``--once`` pour une seule passe.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import smtplib
import socket
import ssl
import time
from datetime import timedelta
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path

from sqlalchemy import func, or_, select, text, update

from .client_models import ClientAccount
from .core import SessionLocal, utcnow
from .email_models import (EmailAutomationRule, EmailDeliveryAttempt, EmailSystemState,
                           OutgoingEmail, OutgoingEmailAttachment)
from .email_service import attachment_share_effective, email_settings, ensure_email_defaults, retry_delay, validate_recipients
from .gmail_api import GmailApiError
from .models import Document, DocumentVersion, Launch, User
from .notification_service import emit_admins, resolve_event


STOP = False


def _stop(*_):
    global STOP
    STOP = True


def _json(value, fallback):
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def heartbeat(db, worker_id: str):
    state = db.get(EmailSystemState, "global") or EmailSystemState(id="global")
    db.add(state); state.worker_id = worker_id; state.worker_heartbeat_at = utcnow()
    resolve_event(db, recipient_type="internal", event_key="email-worker-stopped")
    db.commit()


def claim_batch(worker_id: str) -> list[str]:
    settings = email_settings(); now = utcnow()
    with SessionLocal() as db:
        ensure_email_defaults(db)
        state = db.get(EmailSystemState, "global")
        state.worker_id = worker_id; state.worker_heartbeat_at = now
        # Une tâche dont le worker a disparu pendant la transmission n'est jamais
        # réexpédiée aveuglément : le résultat devient incertain.
        expired = db.scalars(select(OutgoingEmail).where(
            OutgoingEmail.status == "processing", OutgoingEmail.lease_expires_at < now).with_for_update(skip_locked=True)).all()
        for row in expired:
            row.status = "uncertain"; row.last_error_code = "lease_expired"
            row.last_error = "Worker interrompu pendant le traitement ; décision humaine requise avant toute réexpédition."
            row.locked_by = None; row.lease_expires_at = None
        if state.suspended or not settings.worker_enabled:
            db.commit(); return []
        # Verrou transactionnel PostgreSQL partagé par tous les workers pour la
        # réservation de capacité. Il est libéré avant tout appel SMTP.
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('framatex_email_quota'))"))
        real = OutgoingEmail.mode != "simulation"
        minute_count = db.scalar(select(func.count(OutgoingEmail.id)).where(real,
            OutgoingEmail.status.in_(("processing", "accepted_smtp")),
            func.coalesce(OutgoingEmail.accepted_at, OutgoingEmail.locked_at) >= now - timedelta(minutes=1))) or 0
        daily_count = db.scalar(select(func.coalesce(func.sum(OutgoingEmail.recipient_count), 0)).where(real,
            OutgoingEmail.status.in_(("processing", "accepted_smtp")),
            func.coalesce(OutgoingEmail.accepted_at, OutgoingEmail.locked_at) >= now - timedelta(hours=24))) or 0
        if minute_count >= settings.messages_per_minute or daily_count >= settings.daily_recipient_limit:
            reason = (f"Quota interne atteint : {daily_count}/{settings.daily_recipient_limit} destinataires sur 24 h."
                      if daily_count >= settings.daily_recipient_limit else
                      f"Cadence interne atteinte : {minute_count}/{settings.messages_per_minute} messages par minute.")
            state.last_error = reason
            emit_admins(db, event_key="email-quota", kind="email_failure", title="Envois email temporairement limités",
                message=reason, priority="high", action_required=True, action_label="Ouvrir la messagerie",
                target_kind="email_settings", target_id="global")
            db.commit(); return []
        if state.last_error.startswith(("Quota interne atteint", "Cadence interne atteinte")):
            state.last_error = ""
            resolve_event(db, recipient_type="internal", event_key="email-quota")
        room_messages = settings.messages_per_minute - minute_count
        room_recipients = settings.daily_recipient_limit - daily_count
        rows = db.scalars(select(OutgoingEmail).where(
            OutgoingEmail.status.in_(("pending", "retry", "scheduled")),
            or_(OutgoingEmail.next_attempt_at.is_(None), OutgoingEmail.next_attempt_at <= now),
            or_(OutgoingEmail.scheduled_at.is_(None), OutgoingEmail.scheduled_at <= now))
            .order_by(OutgoingEmail.created_at).with_for_update(skip_locked=True)
            .limit(min(settings.batch_size, room_messages))).all()
        claimed = []
        for row in rows:
            if row.mode != "simulation" and row.recipient_count > room_recipients:
                continue
            row.status = "processing"; row.locked_by = worker_id; row.locked_at = now
            row.lease_expires_at = now + timedelta(minutes=5); row.attempt_count += 1
            row.smtp_message_id = row.smtp_message_id or make_msgid(domain="framatex.local")
            claimed.append(row.id)
            if row.mode != "simulation": room_recipients -= row.recipient_count
        db.commit(); return claimed


def _attachment_rows(db, row):
    from .main import STORAGE, is_admin
    attachments = db.scalars(select(OutgoingEmailAttachment).where(
        OutgoingEmailAttachment.email_id == row.id)).all()
    if row.created_by:
        author = db.get(User, row.created_by)
        if not author or not author.active or not is_admin(author):
            raise PermissionError("L'auteur n'est plus administrateur actif")
    if row.recipient_user_id:
        recipient = db.get(User, row.recipient_user_id)
        recipients = set(_json(row.to_json, []) + _json(row.cc_json, []) + _json(row.bcc_json, []))
        if not recipient or not recipient.active or recipient.email.lower() not in recipients:
            raise PermissionError("Le collaborateur destinataire n'est plus actif ou son adresse a changé")
        rule = db.get(EmailAutomationRule, row.automation_rule_id) if row.automation_rule_id else None
        if rule and rule.recipient_kind == "admins" and not is_admin(recipient):
            raise PermissionError("Le destinataire n'est plus administrateur")
        if row.launch_id:
            from .access import accessible
            launch = db.get(Launch, row.launch_id)
            if not launch or not accessible(db, recipient, launch):
                raise PermissionError("L'accès du destinataire à la commande a été retiré")
    # A client association is contextual metadata for a plain email. It is a
    # recipient authorization requirement only when protected documents are
    # actually attached; replacing a suggested address must not suspend a
    # simple external message.
    if row.client_id and attachments:
        client = db.get(ClientAccount, row.client_id)
        recipients = set(_json(row.to_json, []) + _json(row.cc_json, []) + _json(row.bcc_json, []))
        if not client:
            raise PermissionError("Le Client associé n'existe plus")
        from .main import is_admin
        from .access import accessible
        launch = db.get(Launch, row.launch_id) if row.launch_id else None
        client_email = client.email.lower()
        for address in recipients:
            if address.lower() == client_email:
                continue
            internal = db.scalar(select(User).where(func.lower(User.email) == address.lower(), User.active.is_(True)))
            if internal and (is_admin(internal) or (launch is not None and accessible(db, internal, launch))):
                continue
            raise PermissionError(f"Le destinataire {address} n'est pas autorisé à recevoir les pièces jointes protégées")
    elif attachments:
        raise PermissionError("Un Client autorisé est requis pour partager une pièce jointe")
    result, total = [], 0
    settings = email_settings()
    for item in attachments:
        version = db.get(DocumentVersion, item.document_version_id)
        document = db.get(Document, version.document_id) if version else None
        if (not version or not document or not row.client_id
                or not attachment_share_effective(db, version, launch_id=row.launch_id, client_id=row.client_id)):
            raise PermissionError("Une pièce jointe n'est plus autorisée au partage")
        path = STORAGE / version.disk_name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item.sha256:
            raise FileNotFoundError("Pièce jointe absente ou empreinte invalide")
        total += item.size
        if item.size > settings.max_attachment_bytes or total > settings.max_message_bytes:
            raise ValueError("Pièces jointes trop volumineuses")
        result.append((item, path))
    return result


def _mime(row, attachments):
    msg = EmailMessage()
    msg["From"] = formataddr((row.from_name, row.from_address))
    msg["To"] = ", ".join(_json(row.to_json, []))
    cc = _json(row.cc_json, [])
    if cc: msg["Cc"] = ", ".join(cc)
    # Gmail API derives recipients from the raw headers only: without Bcc the
    # hidden recipients are silently dropped. Gmail strips it from the To/Cc
    # copies, and smtplib.send_message removes it before SMTP transmission.
    bcc = _json(row.bcc_json, [])
    if bcc: msg["Bcc"] = ", ".join(bcc)
    msg["Subject"] = row.subject
    msg["Message-ID"] = row.smtp_message_id
    msg["X-FRAMATEX-Message-ID"] = row.id
    text_body = row.text_body + (("\n\n" + row.signature) if row.signature else "")
    html_body = row.html_body + (("<hr><p>" + row.signature.replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>") + "</p>") if row.signature else "")
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    logo = Path(__file__).resolve().parents[1] / "static" / "landing" / "logo-framatex.jpg"
    if "cid:framatex-logo" in html_body and logo.is_file():
        msg.get_payload()[-1].add_related(logo.read_bytes(), maintype="image", subtype="jpeg",
                                          cid="<framatex-logo>", filename="logo-framatex.jpg")
    for item, path in attachments:
        maintype, _, subtype = item.content_type.partition("/")
        msg.add_attachment(path.read_bytes(), maintype=maintype or "application", subtype=subtype or "octet-stream", filename=item.filename)
    return msg


def _record_result(email_id: str, worker_id: str, *, outcome: str, code: str = "", detail: str = "",
                   accepted=None, rejected=None, provider_message_id: str | None = None):
    now = utcnow()
    with SessionLocal() as db:
        row = db.get(OutgoingEmail, email_id)
        if not row: return
        attempt = EmailDeliveryAttempt(email_id=row.id, worker_id=worker_id, attempt_number=row.attempt_count,
            outcome=outcome, error_code=code or None, detail=detail[:2000], started_at=row.locked_at or now, finished_at=now)
        db.add(attempt)
        row.locked_by = None; row.lease_expires_at = None; row.updated_at = now
        if provider_message_id:
            row.smtp_message_id = provider_message_id
        if outcome in {"simulation", "accepted_smtp"}:
            row.status = outcome; row.accepted_at = now
            row.accepted_recipients_json = json.dumps(accepted or _json(row.to_json, []) + _json(row.cc_json, []) + _json(row.bcc_json, []))
            row.rejected_recipients_json = json.dumps(rejected or {})
            row.last_error = None; row.last_error_code = None
            resolve_event(db, recipient_type="internal", event_key=f"email-incident:{code}") if code else None
            if row.automation_rule_id:
                rule = db.get(EmailAutomationRule, row.automation_rule_id)
                if rule: rule.sent_count += 1; rule.last_error = None
        elif outcome == "retry":
            if row.attempt_count >= row.max_attempts:
                row.status = "permanent_failure"; row.next_attempt_at = None
                row.last_error_code = "retry_exhausted"; row.last_error = "Nombre maximal de tentatives atteint."
                emit_admins(db, event_key=f"email-incident:retry-exhausted:{row.id}", kind="email_failure",
                    title="Relances email épuisées", message=row.last_error, priority="urgent",
                    action_required=True, action_label="Ouvrir la messagerie",
                    target_kind="email_message", target_id=row.id)
            else:
                row.status = "retry"; row.next_attempt_at = now + retry_delay(row.attempt_count)
                row.last_error_code = code; row.last_error = detail[:2000]
        elif outcome in {"permanent_failure", "uncertain", "suspended"}:
            row.status = outcome; row.last_error_code = code; row.last_error = detail[:2000]
            if row.automation_rule_id:
                rule = db.get(EmailAutomationRule, row.automation_rule_id)
                if rule: rule.error_count += 1; rule.last_error = detail[:2000]
            emit_admins(db, event_key=f"email-incident:{code}", kind="email_failure",
                title="Intervention messagerie requise", message=detail[:500], priority="urgent",
                action_required=True, action_label="Ouvrir la messagerie", target_kind="email_message", target_id=row.id)
            if code in {"smtp_authentication", "smtp_tls", "gmail_not_configured", "gmail_token_authorization", "gmail_authorization"}:
                state = db.get(EmailSystemState, "global") or EmailSystemState(id="global")
                db.add(state); state.suspended = True; state.suspension_reason = detail[:1000]
                state.last_error = detail[:2000]
        if outcome == "accepted_smtp" and rejected:
            emit_admins(db, event_key=f"email-partial:{row.id}", kind="email_failure",
                title="Email partiellement accepté", message="Certains destinataires ont été refusés par SMTP.",
                priority="high", action_required=True, action_label="Examiner les destinataires",
                target_kind="email_message", target_id=row.id)
        db.commit()


def process_one(email_id: str, worker_id: str):
    settings = email_settings(); transmission_started = False
    try:
        with SessionLocal() as db:
            row = db.get(OutgoingEmail, email_id)
            if not row or row.status != "processing" or row.locked_by != worker_id: return
            to, cc, bcc = validate_recipients(_json(row.to_json, []), _json(row.cc_json, []), _json(row.bcc_json, []), settings)
            attachments = _attachment_rows(db, row)
            mime = _mime(row, attachments)
            recipients = to + cc + bcc
            snapshot = {"mode": row.mode, "from": row.from_address, "recipients": recipients,
                        "provider": row.provider or settings.provider}
        if snapshot["mode"] == "simulation":
            _record_result(email_id, worker_id, outcome="simulation", accepted=recipients); return
        if snapshot["provider"] == "gmail_api":
            if not settings.gmail_configured:
                _record_result(email_id, worker_id, outcome="suspended", code="gmail_not_configured",
                               detail="Gmail API non configurée : autorisez OAuth 2.0 avec la permission gmail.send.")
                return
            from . import gmail_api
            transmission_started = True
            message_id = gmail_api.send(mime, settings)
            _record_result(email_id, worker_id, outcome="accepted_smtp", code="gmail_api_accepted",
                           detail="Accepté par Gmail API ; ceci ne prouve ni la livraison ni la lecture.",
                           accepted=recipients, provider_message_id=message_id)
            return
        if not settings.smtp_configured:
            _record_result(email_id, worker_id, outcome="suspended", code="smtp_not_configured",
                           detail="Configuration SMTP incomplète ; aucun envoi effectué."); return
        context = ssl.create_default_context()
        with smtplib.SMTP(settings.host, settings.port, timeout=settings.smtp_timeout) as smtp:
            smtp.ehlo()
            if settings.starttls:
                smtp.starttls(context=context); smtp.ehlo()
            smtp.login(settings.username, settings.password)
            transmission_started = True
            refused = smtp.send_message(mime, from_addr=snapshot["from"], to_addrs=recipients)
        rejected = {address: {"code": value[0], "message": value[1].decode(errors="replace") if isinstance(value[1], bytes) else str(value[1])}
                    for address, value in refused.items()}
        accepted = [address for address in recipients if address not in refused]
        if not accepted:
            _record_result(email_id, worker_id, outcome="permanent_failure", code="all_recipients_refused",
                           detail="Tous les destinataires ont été refusés par le serveur SMTP.", rejected=rejected)
        else:
            _record_result(email_id, worker_id, outcome="accepted_smtp", code="partial_acceptance" if rejected else "",
                           detail="Accepté par le serveur SMTP ; ceci ne prouve pas la livraison.", accepted=accepted, rejected=rejected)
    except PermissionError as exc:
        _record_result(email_id, worker_id, outcome="suspended", code="permission_revoked", detail=str(exc))
    except (FileNotFoundError, ValueError) as exc:
        _record_result(email_id, worker_id, outcome="permanent_failure", code="invalid_content", detail=str(exc))
    except smtplib.SMTPAuthenticationError:
        _record_result(email_id, worker_id, outcome="suspended", code="smtp_authentication",
                       detail="Authentification SMTP refusée. Vérifiez le mot de passe d'application local.")
    except GmailApiError as exc:
        if exc.code in {"gmail_retryable", "gmail_token_network"}:
            _record_result(email_id, worker_id, outcome="retry", code=exc.code, detail="Gmail API temporairement indisponible.")
        elif exc.code == "gmail_network":
            _record_result(email_id, worker_id, outcome="uncertain", code=exc.code,
                           detail="Connexion Gmail interrompue ; réexpédition manuelle requise pour éviter un double envoi.")
        else:
            _record_result(email_id, worker_id, outcome="suspended", code=exc.code,
                           detail="Autorisation Gmail API refusée ou absente ; renouvelez OAuth 2.0.")
    except ssl.SSLError:
        _record_result(email_id, worker_id, outcome="suspended", code="smtp_tls",
                       detail="Échec de validation TLS ; la vérification des certificats reste activée.")
    except smtplib.SMTPResponseException as exc:
        temporary = 400 <= exc.smtp_code < 500
        _record_result(email_id, worker_id, outcome="retry" if temporary else "permanent_failure",
                       code=f"smtp_{exc.smtp_code}", detail="Réponse SMTP temporaire." if temporary else "Rejet SMTP permanent.")
    except (smtplib.SMTPServerDisconnected, socket.timeout, TimeoutError, OSError) as exc:
        _record_result(email_id, worker_id, outcome="uncertain" if transmission_started else "retry",
                       code="smtp_connection", detail=("Connexion interrompue après début de transmission ; réexpédition manuelle requise."
                       if transmission_started else f"Connexion SMTP indisponible : {type(exc).__name__}"))
    except Exception as exc:
        _record_result(email_id, worker_id, outcome="permanent_failure", code="worker_error",
                       detail=f"Erreur interne du worker : {type(exc).__name__}")


def run_once(worker_id: str) -> int:
    ids = claim_batch(worker_id)
    for email_id in ids:
        process_one(email_id, worker_id)
    with SessionLocal() as db: heartbeat(db, worker_id)
    return len(ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--worker-id", default=f"{os.getpid()}-{socket.gethostname()[:30]}")
    args = parser.parse_args()
    signal.signal(signal.SIGINT, _stop); signal.signal(signal.SIGTERM, _stop)
    if args.once:
        return 0 if run_once(args.worker_id) >= 0 else 1
    while not STOP:
        processed = run_once(args.worker_id)
        for _ in range(5 if processed else 20):
            if STOP: break
            time.sleep(.25)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
