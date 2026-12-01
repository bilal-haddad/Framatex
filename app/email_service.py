"""Composition, validation et mise en file des emails FRAMATEX.

Les fonctions de ce module ne font aucun appel réseau. Elles participent à la
transaction métier qui leur fournit la Session SQLAlchemy (transactional outbox).
"""
from __future__ import annotations

import html
import json
import os
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from email.utils import parseaddr

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .core import utcnow
from .email_models import (EmailAutomationRule, EmailSystemState, EmailTemplate,
                           OutgoingEmail, OutgoingEmailAttachment)
from .models import Document, DocumentVersion, User


EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
VAR_RE = re.compile(r"{{\s*([a-z][a-z0-9_]*)\s*}}")


@dataclass(frozen=True)
class EmailSettings:
    mode: str
    provider: str
    host: str
    port: int
    starttls: bool
    username: str
    password: str
    from_address: str
    from_name: str
    automation_enabled: bool
    worker_enabled: bool
    allowed_test_recipients: frozenset[str]
    daily_recipient_limit: int
    messages_per_minute: int
    max_recipients: int
    max_message_bytes: int
    max_attachment_bytes: int
    smtp_timeout: int
    batch_size: int
    gmail_client_id: str
    gmail_client_secret: str
    gmail_refresh_token: str

    @property
    def smtp_configured(self) -> bool:
        return bool(self.host and self.port and self.username and self.password and self.from_address)

    @property
    def gmail_configured(self) -> bool:
        from .gmail_api import configured
        return configured(self)


def _flag(name: str, default: bool = False) -> bool:
    return os.getenv(name, "1" if default else "0").strip().lower() in {"1", "true", "yes", "on"}


def email_settings() -> EmailSettings:
    mode = os.getenv("FRAMATEX_EMAIL_MODE", "simulation").strip().lower().replace("-", "_")
    if mode not in {"simulation", "test_real", "real"}:
        mode = "simulation"
    allowed = frozenset(x.strip().lower() for x in re.split(r"[,;\s]+", os.getenv(
        "FRAMATEX_EMAIL_ALLOWED_TEST_RECIPIENTS", "")) if x.strip())
    return EmailSettings(
        mode=mode, provider=os.getenv("FRAMATEX_EMAIL_PROVIDER", "smtp").strip().lower(),
        host=os.getenv("FRAMATEX_SMTP_HOST", "smtp.gmail.com").strip(),
        port=int(os.getenv("FRAMATEX_SMTP_PORT", "587")), starttls=_flag("FRAMATEX_SMTP_STARTTLS", True),
        username=os.getenv("FRAMATEX_SMTP_USER", "").strip(), password=os.getenv("FRAMATEX_SMTP_PASSWORD", ""),
        from_address=os.getenv("FRAMATEX_EMAIL_FROM_ADDRESS", "").strip(),
        from_name=os.getenv("FRAMATEX_EMAIL_FROM_NAME", "FRAMATEX - Demonstration").strip(),
        automation_enabled=_flag("FRAMATEX_EMAIL_AUTOMATION_ENABLED"),
        worker_enabled=_flag("FRAMATEX_EMAIL_WORKER_ENABLED", True),
        allowed_test_recipients=allowed,
        daily_recipient_limit=max(1, int(os.getenv("FRAMATEX_EMAIL_DAILY_RECIPIENT_LIMIT", "50"))),
        messages_per_minute=max(1, int(os.getenv("FRAMATEX_EMAIL_MESSAGES_PER_MINUTE", "3"))),
        max_recipients=max(1, min(100, int(os.getenv("FRAMATEX_EMAIL_MAX_RECIPIENTS", "20")))),
        max_message_bytes=max(1024, int(os.getenv("FRAMATEX_EMAIL_MAX_MESSAGE_BYTES", "15728640"))),
        max_attachment_bytes=max(1024, int(os.getenv("FRAMATEX_EMAIL_MAX_ATTACHMENT_BYTES", "10485760"))),
        smtp_timeout=max(3, int(os.getenv("FRAMATEX_SMTP_TIMEOUT_SECONDS", "20"))),
        batch_size=max(1, min(50, int(os.getenv("FRAMATEX_EMAIL_BATCH_SIZE", "10")))),
        gmail_client_id=os.getenv("FRAMATEX_GMAIL_CLIENT_ID", "").strip(),
        gmail_client_secret=os.getenv("FRAMATEX_GMAIL_CLIENT_SECRET", ""),
        gmail_refresh_token=os.getenv("FRAMATEX_GMAIL_REFRESH_TOKEN", ""),
    )


def validate_address(value: str) -> str:
    raw = (value or "").strip().lower()
    if any(c in raw for c in "\r\n") or parseaddr(raw)[1] != raw or len(raw) > 254 or not EMAIL_RE.fullmatch(raw):
        raise HTTPException(422, f"Adresse email invalide : {raw[:80] or 'vide'}")
    return raw


def validate_recipients(to: list[str], cc: list[str], bcc: list[str], settings: EmailSettings | None = None):
    settings = settings or email_settings()
    groups = [[validate_address(x) for x in values] for values in (to, cc, bcc)]
    if not groups[0]:
        raise HTTPException(422, "Au moins un destinataire principal est requis")
    flattened = [x for values in groups for x in values]
    if len(flattened) > settings.max_recipients:
        raise HTTPException(422, f"Maximum {settings.max_recipients} destinataires par message")
    if len(set(flattened)) != len(flattened):
        raise HTTPException(422, "Une même adresse ne peut apparaître plusieurs fois")
    if settings.mode == "test_real":
        if not settings.allowed_test_recipients:
            raise HTTPException(409, "Aucun destinataire de test réel n'est autorisé")
        forbidden = sorted(set(flattened) - settings.allowed_test_recipients)
        if forbidden:
            raise HTTPException(403, "Destinataire absent de la liste de test autorisée")
    return groups


def attachment_share_effective(db: Session, version: DocumentVersion, *, launch_id: str, client_id: str) -> bool:
    """Accepte uniquement un partage externe encore effectif dans l'un des workflows existants."""
    from .client_workflow import safe_source
    from .client_workflow_models import ClientSharedDocument
    from .sharing_models import ClientPublication
    if (not version or version.deleted_at or not version.document or version.document.deleted_at
            or version.document.folder.launch_id != launch_id):
        return False
    shared = db.scalar(select(ClientSharedDocument.id).where(
        ClientSharedDocument.client_id == client_id, ClientSharedDocument.document_version_id == version.id,
        ClientSharedDocument.status == "published"))
    if shared and safe_source(db, version):
        return True
    publication = db.scalar(select(ClientPublication).where(
        ClientPublication.launch_id == launch_id, ClientPublication.document_version_id == version.id,
        ClientPublication.status == "published"))
    if not publication:
        return False
    from .sharing_routes import pub_out
    return bool(pub_out(db, publication, version.document.folder.launch)["effective"])


def _safe_html_from_text(value: str) -> str:
    def paragraph(raw: str) -> str:
        safe = html.escape(raw)
        safe = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", safe)
        safe = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", safe)
        return f"<p>{safe.replace(chr(10), '<br>')}</p>"
    return "".join(paragraph(p) for p in value.split("\n\n") if p.strip())


def _email_html(value: str) -> str:
    """Gabarit responsive sans ressource distante ni lien localhost."""
    body = _safe_html_from_text(value)
    return ("<!doctype html><html><head><meta name=viewport content='width=device-width'></head>"
            "<body style='margin:0;background:#f4f6f4;font-family:Arial,sans-serif;color:#173f31'>"
            "<table role=presentation width='100%' cellspacing=0 cellpadding=0><tr><td align=center style='padding:24px 12px'>"
            "<table role=presentation width='100%' style='max-width:620px;background:#fff;border-radius:14px;overflow:hidden'>"
            "<tr><td style='background:#173f31;padding:18px 24px;color:#fff'>"
            "<img src='cid:framatex-logo' width='42' height='42' alt='FRAMATEX' style='vertical-align:middle;border-radius:8px'>"
            " <strong style='font-size:18px;margin-left:10px'>FRAMATEX</strong></td></tr>"
            f"<tr><td style='padding:28px 24px;line-height:1.55'>{body}</td></tr>"
            "<tr><td style='padding:16px 24px;background:#eef2ef;color:#53645d;font-size:12px'>"
            "FRAMATEX · Communication liée à votre activité documentaire</td></tr>"
            "</table></td></tr></table></body></html>")


DEFAULT_TEMPLATES = {
    "registration_received": ("Inscription Client reçue", "Inscription FRAMATEX reçue",
        "Bonjour {{client_name}},\n\nVotre inscription a bien été reçue. Elle reste soumise à validation par FRAMATEX.",
        ["client_name"]),
    "account_activated": ("Compte Client activé", "Votre compte FRAMATEX est activé",
        "Bonjour {{client_name}},\n\nVotre compte FRAMATEX est activé.", ["client_name"]),
    "order_received": ("Demande reçue", "Demande {{request_number}} reçue",
        "Bonjour {{client_name}},\n\nVotre demande {{request_number}} concernant {{project_name}} a été reçue le {{date}}.",
        ["client_name", "request_number", "project_name", "date"]),
    "order_accepted": ("Commande acceptée", "Commande {{order_reference}} acceptée",
        "Bonjour {{client_name}},\n\nVotre demande a été acceptée et le Dossier Jaune {{order_reference}} a été créé.",
        ["client_name", "order_reference"]),
    "order_rejected": ("Demande refusée", "Décision concernant {{request_number}}",
        "Bonjour {{client_name}},\n\nLa demande {{request_number}} n'a pas été retenue. Motif communicable : {{rejection_reason}}",
        ["client_name", "request_number", "rejection_reason"]),
    "document_requested": ("Document demandé", "Document complémentaire demandé — {{request_number}}",
        "Bonjour {{client_name}},\n\nMerci de transmettre le document suivant : {{document_name}}. {{action_expected}}",
        ["client_name", "request_number", "document_name", "action_expected", "deadline"]),
    "document_correction": ("Correction demandée", "Correction demandée — {{document_name}}",
        "Bonjour {{client_name}},\n\nUne correction est demandée pour {{document_name}} : {{action_expected}}",
        ["client_name", "document_name", "action_expected"]),
    "document_shared": ("Document partagé", "Document disponible — {{document_name}}",
        "Bonjour {{client_name}},\n\nLe document {{document_name}} a été partagé dans votre espace FRAMATEX.",
        ["client_name", "document_name", "order_reference"]),
    "assignment": ("Affectation technicien", "Nouvelle affectation — {{order_reference}}",
        "Bonjour {{recipient_name}},\n\nLa commande {{order_reference}} vous est attribuée. Sous-dossiers : {{folders}}.",
        ["recipient_name", "order_reference", "folders"]),
    "admin_alert": ("Alerte administrateur", "FRAMATEX — {{alert_title}}",
        "{{alert_title}}\n\n{{alert_message}}", ["alert_title", "alert_message"]),
    "internal_action": ("Action collaborateur", "Action FRAMATEX — {{order_reference}}",
        "Bonjour {{recipient_name}},\n\n{{action_title}}\n\n{{action_message}}\n\nCommande : {{order_reference}}.",
        ["recipient_name", "action_title", "action_message", "order_reference"]),
}

DEFAULT_RULES = {
    "client.registration_received": ("Confirmation d'inscription", "client", "registration_received"),
    "client.account_activated": ("Activation du compte", "client", "account_activated"),
    "client.order_received": ("Confirmation de demande", "client", "order_received"),
    "client.order_accepted": ("Confirmation de commande", "client", "order_accepted"),
    "client.order_rejected": ("Refus de demande", "client", "order_rejected"),
    "client.document_requested": ("Demande de document", "client", "document_requested"),
    "client.document_correction": ("Correction documentaire", "client", "document_correction"),
    "client.document_shared": ("Document partagé", "client", "document_shared"),
    "internal.assignment": ("Nouvelle affectation", "internal", "assignment"),
    "admin.email_incident": ("Incident de messagerie", "admins", "admin_alert"),
    "admin.client_registration": ("Nouvelle inscription Client", "admins", "admin_alert"),
    "admin.order_received": ("Nouvelle demande Client", "admins", "admin_alert"),
    "admin.assignment_pending": ("Commande en attente d'affectation", "admins", "admin_alert"),
    "admin.document_review": ("Document Client à vérifier", "admins", "admin_alert"),
    "internal.approval": ("Validation documentaire", "internal", "internal_action"),
    "internal.impact": ("Impact documentaire", "internal", "internal_action"),
    "internal.quality_recheck": ("Contrôle qualité", "internal", "internal_action"),
}


def ensure_email_defaults(db: Session):
    now = utcnow()
    for key, (name, subject, text, variables) in DEFAULT_TEMPLATES.items():
        if not db.get(EmailTemplate, key):
            db.add(EmailTemplate(key=key, name=name, subject_template=subject, text_template=text,
                html_template=_email_html(text), allowed_variables_json=json.dumps(variables), updated_at=now))
    db.flush()
    for event, (name, recipient, template) in DEFAULT_RULES.items():
        if not db.get(EmailAutomationRule, event):
            db.add(EmailAutomationRule(event_name=event, name=name, recipient_kind=recipient,
                template_key=template, enabled=False, updated_at=now))
    if not db.get(EmailSystemState, "global"):
        db.add(EmailSystemState(id="global", updated_at=now))
    db.flush()


def template_variables(template: EmailTemplate) -> set[str]:
    return set(VAR_RE.findall(template.subject_template + template.text_template + template.html_template))


def validate_template(template: EmailTemplate):
    allowed = set(json.loads(template.allowed_variables_json or "[]"))
    unknown = template_variables(template) - allowed
    if unknown:
        raise HTTPException(422, "Variables non autorisées : " + ", ".join(sorted(unknown)))
    if re.search(r"<\s*(script|iframe|object|style)|javascript:", template.html_template, re.I):
        raise HTTPException(422, "HTML actif interdit dans un modèle")


def render_template(template: EmailTemplate, context: dict) -> tuple[str, str, str]:
    validate_template(template)
    allowed = set(json.loads(template.allowed_variables_json or "[]"))
    values = {key: str(context.get(key, "")) for key in allowed}
    plain = lambda m: values.get(m.group(1), "")
    escaped = lambda m: html.escape(values.get(m.group(1), ""))
    return (VAR_RE.sub(plain, template.subject_template), VAR_RE.sub(plain, template.text_template),
            VAR_RE.sub(escaped, template.html_template))


def message_out(row: OutgoingEmail, attachments: list[OutgoingEmailAttachment] | None = None) -> dict:
    provider_status = "accepted_gmail_api" if row.status == "accepted_smtp" and row.provider == "gmail_api" else row.status
    return {"id": row.id, "status": row.status, "origin": row.origin, "mode": row.mode,
        "provider_status": provider_status,
        "provider": row.provider, "event_key": row.event_key, "from_address": row.from_address,
        "provider_message_id": row.smtp_message_id,
        "from_name": row.from_name, "to": json.loads(row.to_json), "cc": json.loads(row.cc_json),
        "bcc": json.loads(row.bcc_json), "subject": row.subject, "text_body": row.text_body,
        "html_body": row.html_body, "signature": row.signature, "client_id": row.client_id,
        "recipient_user_id": row.recipient_user_id,
        "launch_id": row.launch_id, "template_id": row.template_id,
        "automation_rule_id": row.automation_rule_id, "scheduled_at": row.scheduled_at.isoformat() if row.scheduled_at else None,
        "attempt_count": row.attempt_count, "max_attempts": row.max_attempts,
        "accepted_at": row.accepted_at.isoformat() if row.accepted_at else None,
        "accepted_recipients": json.loads(row.accepted_recipients_json),
        "rejected_recipients": json.loads(row.rejected_recipients_json),
        "last_error_code": row.last_error_code, "last_error": row.last_error,
        "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
        "attachments": [{"id": a.id, "version_id": a.document_version_id, "filename": a.filename,
                         "content_type": a.content_type, "size": a.size, "sha256": a.sha256}
                        for a in (attachments or [])]}


def create_message(db: Session, *, idempotency_key: str, to: list[str], cc: list[str], bcc: list[str],
                   subject: str, text_body: str, html_body: str | None = None, signature: str = "",
                   status: str = "draft", origin: str = "manual", created_by: str | None = None,
                   recipient_user_id: str | None = None,
                   client_id: str | None = None, launch_id: str | None = None,
                   template_id: str | None = None, automation_rule_id: str | None = None,
                   event_key: str | None = None, attachment_versions: list[DocumentVersion] | None = None,
                   mode: str | None = None) -> OutgoingEmail:
    settings = email_settings()
    to, cc, bcc = validate_recipients(to, cc, bcc, settings)
    subject = subject.strip()
    text_body = text_body.strip()
    if not subject or len(subject) > 300 or any(c in subject for c in "\r\n"):
        raise HTTPException(422, "Objet obligatoire et sans saut de ligne")
    if not text_body or len(text_body) > 100_000:
        raise HTTPException(422, "Corps du message obligatoire ou trop volumineux")
    html_body = html_body or _safe_html_from_text(text_body)
    if len(html_body) > 200_000 or re.search(r"<\s*(script|iframe|object)|javascript:", html_body, re.I):
        raise HTTPException(422, "Contenu HTML non autorisé")
    existing = db.scalar(select(OutgoingEmail).where(OutgoingEmail.idempotency_key == idempotency_key))
    if existing:
        return existing
    row = OutgoingEmail(idempotency_key=idempotency_key[:180], status=status, origin=origin,
        mode=mode or settings.mode, provider=settings.provider, event_key=event_key,
        from_address=validate_address(settings.from_address or settings.username or "noreply@framatex.local"),
        from_name=settings.from_name, to_json=json.dumps(to), cc_json=json.dumps(cc), bcc_json=json.dumps(bcc),
        recipient_count=len(to) + len(cc) + len(bcc), subject=subject, text_body=text_body,
        html_body=html_body, signature=signature.strip(), created_by=created_by,
        recipient_user_id=recipient_user_id, client_id=client_id,
        launch_id=launch_id, template_id=template_id, automation_rule_id=automation_rule_id,
        next_attempt_at=utcnow() if status == "pending" else None)
    db.add(row); db.flush()
    for version in attachment_versions or []:
        db.add(OutgoingEmailAttachment(email_id=row.id, document_version_id=version.id,
            filename=version.original_name, content_type=version.content_type, size=version.size, sha256=version.sha256))
    return row


def enqueue_automation(db: Session, event_name: str, *, recipients: list[str], context: dict,
                       event_key: str, client_id: str | None = None, launch_id: str | None = None,
                       recipient_user_id: str | None = None,
                       force_simulation: bool = False) -> OutgoingEmail | None:
    settings = email_settings()
    rule = db.get(EmailAutomationRule, event_name)
    if not rule or (not force_simulation and (not settings.automation_enabled or not rule.enabled)):
        return None
    template = db.get(EmailTemplate, rule.template_key)
    if not template or not template.active:
        return None
    subject, text, html_body = render_template(template, context)
    key = f"automatic:{event_name}:{event_key}:{','.join(sorted(x.lower() for x in recipients))}"
    row = create_message(db, idempotency_key=key, to=recipients, cc=[], bcc=[], subject=subject,
        text_body=text, html_body=html_body, status="pending", origin="automatic", client_id=client_id,
        recipient_user_id=recipient_user_id,
        launch_id=launch_id, template_id=template.key, automation_rule_id=event_name, event_key=event_key,
        mode="simulation" if force_simulation else settings.mode)
    rule.last_executed_at = utcnow()
    return row


def retry_delay(attempt: int) -> timedelta:
    base = min(3600, 30 * (2 ** max(0, attempt - 1)))
    return timedelta(seconds=base + secrets.randbelow(max(2, base // 4)))
