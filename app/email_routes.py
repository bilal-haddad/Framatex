"""API administrateur de messagerie, brouillons et supervision de l'outbox."""
from __future__ import annotations

import json
import smtplib
import ssl
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .client_models import ClientAccount
from .core import get_current_user, get_db, utcnow
from .email_models import (EmailAutomationRule, EmailDeliveryAttempt, EmailSystemState, EmailTemplate,
                           OutgoingEmail, OutgoingEmailAttachment)
from .email_service import (attachment_share_effective, create_message, email_settings, enqueue_automation, ensure_email_defaults,
                            message_out, render_template, validate_address, validate_template)
from .internal_models import LaunchOperations
from .models import Document, DocumentVersion, Launch, User
from .sharing_models import ClientPublication
from .client_workflow_models import ClientSharedDocument
from .gmail_api import GmailApiError

router = APIRouter(tags=["Messagerie sortante"])


def admin(user: User):
    from .main import admin_only
    admin_only(user)


class ComposeIn(BaseModel):
    to: list[str] = Field(default_factory=list, max_length=20)
    cc: list[str] = Field(default_factory=list, max_length=20)
    bcc: list[str] = Field(default_factory=list, max_length=20)
    client_ids: list[str] = Field(default_factory=list, max_length=20)
    user_ids: list[str] = Field(default_factory=list, max_length=20)
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=100_000)
    signature: str = Field(default="", max_length=5_000)
    launch_id: str | None = None
    client_id: str | None = None
    attachment_version_ids: list[str] = Field(default_factory=list, max_length=20)
    send: bool = False


class DraftPatch(ComposeIn):
    send: bool = False


class TemplatePatch(BaseModel):
    subject_template: str = Field(min_length=1, max_length=300)
    text_template: str = Field(min_length=1, max_length=100_000)
    html_template: str = Field(min_length=1, max_length=200_000)
    active: bool = True


class RulePatch(BaseModel):
    enabled: bool
    template_key: str
    reminder_minutes: int | None = Field(default=None, ge=5, le=525600)


class SimulationIn(BaseModel):
    recipient: str
    context: dict[str, str] = Field(default_factory=dict)


class SuspendIn(BaseModel):
    suspended: bool
    reason: str = Field(default="", max_length=1000)


class TestMessageIn(BaseModel):
    recipient: str


def _attachments(db: Session, ids: list[str], *, launch_id: str | None, client_id: str | None):
    if not ids: return []
    if not launch_id or not client_id:
        raise HTTPException(422, "Une commande et un Client sont requis pour joindre des documents")
    ops = db.get(LaunchOperations, launch_id)
    if not ops or ops.client_account_id != client_id:
        raise HTTPException(403, "Le Client n'est pas rattaché à cette commande")
    versions = db.scalars(select(DocumentVersion).where(DocumentVersion.id.in_(ids))).all()
    if len(versions) != len(set(ids)):
        raise HTTPException(422, "Version jointe introuvable")
    for version in versions:
        document = db.get(Document, version.document_id)
        if (not document or not attachment_share_effective(db, version, launch_id=launch_id, client_id=client_id)):
            raise HTTPException(403, "Pièce jointe non autorisée au partage externe")
    return versions


def _validate_attachment_recipients(db: Session, addresses: list[str], *, launch_id: str | None,
                                    client_id: str | None) -> None:
    """Every To/CC/BCC recipient must be allowed when documents are attached.

    The registered client may receive its published documents. Internal active
    users may also receive them when they are administrators or can access the
    associated order. A free external address never inherits the client's
    authorization merely because it appears beside an authorized recipient.
    """
    if not client_id:
        return
    client = db.get(ClientAccount, client_id)
    if not client:
        raise HTTPException(422, "Client associé introuvable")
    allowed_client = validate_address(client.email)
    launch = db.get(Launch, launch_id) if launch_id else None
    from .main import is_admin
    from .access import accessible
    for address in {validate_address(x) for x in addresses}:
        if address == allowed_client:
            continue
        internal = db.scalar(select(User).where(func.lower(User.email) == address, User.active.is_(True)))
        if internal and (is_admin(internal) or (launch is not None and accessible(db, internal, launch))):
            continue
        raise HTTPException(403, f"Le destinataire {address} n'est pas autorisé à recevoir les pièces jointes protégées")


def _resolve_recipients(db: Session, payload: ComposeIn):
    to = list(payload.to)
    clients = db.scalars(select(ClientAccount).where(ClientAccount.id.in_(payload.client_ids))).all() if payload.client_ids else []
    users = db.scalars(select(User).where(User.id.in_(payload.user_ids), User.active.is_(True))).all() if payload.user_ids else []
    if len(clients) != len(set(payload.client_ids)) or len(users) != len(set(payload.user_ids)):
        raise HTTPException(422, "Destinataire sélectionné introuvable ou inactif")
    to.extend(client.email for client in clients); to.extend(user.email for user in users)
    return to, payload.cc, payload.bcc


def _message(db, row):
    attachments = db.scalars(select(OutgoingEmailAttachment).where(OutgoingEmailAttachment.email_id == row.id)).all()
    return message_out(row, attachments)


@router.get("/api/email/recipients")
def recipients(q: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); needle = f"%{q.strip().lower()}%"
    clients = db.scalars(select(ClientAccount).where(ClientAccount.status == "active",
        or_(func.lower(ClientAccount.raison_sociale).like(needle), func.lower(ClientAccount.email).like(needle)))
        .order_by(ClientAccount.raison_sociale).limit(50)).all()
    people = db.scalars(select(User).where(User.active.is_(True),
        or_(func.lower(User.name).like(needle), func.lower(User.email).like(needle))).order_by(User.name).limit(50)).all()
    return {"clients": [{"id": x.id, "name": x.raison_sociale, "email": x.email, "code": x.client_code} for x in clients],
            "users": [{"id": x.id, "name": x.name, "email": x.email} for x in people]}


@router.get("/api/email/attachment-options")
def attachment_options(launch_id: str, client_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); ops = db.get(LaunchOperations, launch_id)
    if not ops or ops.client_account_id != client_id: return []
    rows = db.scalars(select(ClientPublication).where(ClientPublication.launch_id == launch_id,
        ClientPublication.status == "published").order_by(ClientPublication.created_at.desc())).all()
    shared = db.scalars(select(ClientSharedDocument).where(ClientSharedDocument.client_id == client_id,
        ClientSharedDocument.status == "published").order_by(ClientSharedDocument.published_at.desc())).all()
    version_ids = list(dict.fromkeys([x.document_version_id for x in rows] + [x.document_version_id for x in shared]))
    result = []
    for version_id in version_ids:
        version = db.get(DocumentVersion, version_id)
        document = db.get(Document, version.document_id) if version else None
        if version and document and attachment_share_effective(db, version, launch_id=launch_id, client_id=client_id):
            result.append({"version_id": version.id, "title": document.title, "filename": version.original_name,
                           "size": version.size, "sha256": version.sha256})
    return result


@router.get("/api/email/launches/{launch_id}/contact-context")
def contact_context(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user)
    launch = db.get(Launch, launch_id)
    if not launch:
        raise HTTPException(404, "Commande introuvable")
    ops = db.get(LaunchOperations, launch_id)
    client = db.get(ClientAccount, ops.client_account_id) if ops and ops.client_account_id else None
    return {"launch": {"id": launch.id, "name": launch.name, "order_ref": launch.order_ref},
            "client": ({"id": client.id, "name": client.raison_sociale, "email": client.email,
                        "status": client.status} if client else None)}


@router.post("/api/email/messages", status_code=201)
def compose(payload: ComposeIn, idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user)
    to, cc, bcc = _resolve_recipients(db, payload)
    versions = _attachments(db, payload.attachment_version_ids, launch_id=payload.launch_id, client_id=payload.client_id)
    if versions:
        _validate_attachment_recipients(db, to + cc + bcc, launch_id=payload.launch_id, client_id=payload.client_id)
    key = (idempotency_key or f"manual:{user.id}:{uuid.uuid4()}")[:180]
    row = create_message(db, idempotency_key=key, to=to, cc=cc, bcc=bcc, subject=payload.subject,
        text_body=payload.body, signature=payload.signature, status="pending" if payload.send else "draft",
        created_by=user.id, client_id=payload.client_id, launch_id=payload.launch_id,
        attachment_versions=versions)
    from .main import audit
    audit(db, user, "email.queue" if payload.send else "email.draft.create", "outgoing_email", row.id,
          {"mode": row.mode, "recipients": row.recipient_count, "launch": row.launch_id})
    db.commit(); return _message(db, row)


@router.patch("/api/email/messages/{message_id}")
def update_draft(message_id: str, payload: DraftPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); row = db.get(OutgoingEmail, message_id)
    if not row or row.status != "draft": raise HTTPException(409, "Seul un brouillon peut être modifié")
    to, cc, bcc = _resolve_recipients(db, payload)
    versions = _attachments(db, payload.attachment_version_ids, launch_id=payload.launch_id, client_id=payload.client_id)
    if versions:
        _validate_attachment_recipients(db, to + cc + bcc, launch_id=payload.launch_id, client_id=payload.client_id)
    # Valide le contenu avec le même constructeur, sans conserver la ligne temporaire.
    temp = create_message(db, idempotency_key=f"validate:{uuid.uuid4()}", to=to, cc=cc, bcc=bcc,
        subject=payload.subject, text_body=payload.body, signature=payload.signature, status="draft",
        created_by=user.id, client_id=payload.client_id, launch_id=payload.launch_id)
    row.to_json=temp.to_json; row.cc_json=temp.cc_json; row.bcc_json=temp.bcc_json; row.recipient_count=temp.recipient_count
    row.subject=temp.subject; row.text_body=temp.text_body; row.html_body=temp.html_body; row.signature=temp.signature
    row.client_id=payload.client_id; row.launch_id=payload.launch_id; db.delete(temp); db.flush()
    db.query(OutgoingEmailAttachment).filter(OutgoingEmailAttachment.email_id == row.id).delete()
    for version in versions:
        db.add(OutgoingEmailAttachment(email_id=row.id, document_version_id=version.id, filename=version.original_name,
            content_type=version.content_type, size=version.size, sha256=version.sha256))
    db.commit(); return _message(db, row)


@router.post("/api/email/messages/{message_id}/send")
def send_draft(message_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); row = db.get(OutgoingEmail, message_id)
    if not row: raise HTTPException(404, "Message introuvable")
    if row.status == "draft": row.status="pending"; row.next_attempt_at=utcnow(); db.commit()
    elif row.status not in {"pending", "scheduled", "retry"}: raise HTTPException(409, "Message déjà traité")
    return _message(db, row)


@router.get("/api/email/messages")
def messages(status: str = "", origin: str = "", q: str = "", launch_id: str = "",
             date_from: date | None = None, date_to: date | None = None,
             offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); query = select(OutgoingEmail)
    if status:
        statuses = [value.strip() for value in status.split(",") if value.strip()]
        query=query.where(OutgoingEmail.status.in_(statuses))
    if origin: query=query.where(OutgoingEmail.origin == origin)
    if launch_id: query=query.where(OutgoingEmail.launch_id == launch_id)
    if q:
        like=f"%{q.lower()}%"
        launch_ids = select(Launch.id).where(or_(func.lower(Launch.name).like(like),
                                                  func.lower(Launch.order_ref).like(like)))
        query=query.where(or_(func.lower(OutgoingEmail.subject).like(like),
                              func.lower(OutgoingEmail.to_json).like(like),
                              OutgoingEmail.launch_id.in_(launch_ids)))
    if date_from: query=query.where(OutgoingEmail.created_at >= datetime.combine(date_from, datetime.min.time(), timezone.utc))
    if date_to: query=query.where(OutgoingEmail.created_at < datetime.combine(date_to + timedelta(days=1), datetime.min.time(), timezone.utc))
    total=db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows=db.scalars(query.order_by(OutgoingEmail.created_at.desc()).offset(offset).limit(limit)).all()
    return {"total":total,"offset":offset,"limit":limit,"items":[_message(db,row) for row in rows]}


@router.get("/api/email/messages/{message_id}")
def message_detail(message_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); row=db.get(OutgoingEmail,message_id)
    if not row: raise HTTPException(404,"Message introuvable")
    attempts=db.scalars(select(EmailDeliveryAttempt).where(EmailDeliveryAttempt.email_id==row.id)
                        .order_by(EmailDeliveryAttempt.started_at.desc())).all()
    return {**_message(db,row),"attempts":[{"number":a.attempt_number,"outcome":a.outcome,"error_code":a.error_code,
        "detail":a.detail,"started_at":a.started_at.isoformat(),"finished_at":a.finished_at.isoformat() if a.finished_at else None} for a in attempts]}


@router.post("/api/email/messages/{message_id}/retry")
def retry(message_id: str, confirm_uncertain: bool = False,
          user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); row=db.get(OutgoingEmail,message_id)
    if not row or row.status not in {"permanent_failure","suspended","uncertain"}: raise HTTPException(409,"Message non éligible à une relance")
    if row.status == "uncertain" and not confirm_uncertain:
        raise HTTPException(409, "Résultat incertain : une confirmation humaine explicite est requise")
    row.status="pending"; row.next_attempt_at=utcnow(); row.last_error=None; row.last_error_code=None; db.commit(); return _message(db,row)


@router.post("/api/email/messages/{message_id}/cancel")
def cancel(message_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); row=db.get(OutgoingEmail,message_id)
    if not row or row.status not in {"draft","pending","retry","scheduled"}: raise HTTPException(409,"Message déjà transmis ou en cours")
    row.status="canceled"; row.canceled_at=utcnow(); db.commit(); return _message(db,row)


@router.get("/api/email/templates")
def templates(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); ensure_email_defaults(db); db.commit()
    return [{"key":x.key,"name":x.name,"subject_template":x.subject_template,"text_template":x.text_template,
             "html_template":x.html_template,"variables":json.loads(x.allowed_variables_json),"active":x.active}
            for x in db.scalars(select(EmailTemplate).order_by(EmailTemplate.name))]


@router.patch("/api/email/templates/{key}")
def update_template(key: str, payload: TemplatePatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); row=db.get(EmailTemplate,key)
    if not row: raise HTTPException(404,"Modèle introuvable")
    row.subject_template=payload.subject_template; row.text_template=payload.text_template
    row.html_template=payload.html_template; row.active=payload.active; row.updated_by=user.id
    validate_template(row); db.commit(); return {"key":row.key,"active":row.active}


@router.get("/api/email/automations")
def automations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); ensure_email_defaults(db); db.commit()
    return [{"event_name":x.event_name,"name":x.name,"recipient_kind":x.recipient_kind,"template_key":x.template_key,
             "enabled":x.enabled,"reminder_minutes":x.reminder_minutes,"last_executed_at":x.last_executed_at.isoformat() if x.last_executed_at else None,
             "sent_count":x.sent_count,"error_count":x.error_count,"last_error":x.last_error}
            for x in db.scalars(select(EmailAutomationRule).order_by(EmailAutomationRule.name))]


@router.patch("/api/email/automations/{event_name}")
def update_rule(event_name: str, payload: RulePatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); row=db.get(EmailAutomationRule,event_name)
    if not row or not db.get(EmailTemplate,payload.template_key): raise HTTPException(404,"Règle ou modèle introuvable")
    row.enabled=payload.enabled; row.template_key=payload.template_key; row.reminder_minutes=payload.reminder_minutes; row.updated_by=user.id
    db.commit(); return {"event_name":row.event_name,"enabled":row.enabled}


@router.post("/api/email/automations/{event_name}/simulate",status_code=201)
def simulate_rule(event_name: str, payload: SimulationIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); ensure_email_defaults(db); address=validate_address(payload.recipient)
    row=enqueue_automation(db,event_name,recipients=[address],context=payload.context,
        event_key=f"simulation:{uuid.uuid4()}",force_simulation=True)
    if not row: raise HTTPException(404,"Règle ou modèle indisponible")
    db.commit(); return _message(db,row)


@router.get("/api/email/config")
def config(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); ensure_email_defaults(db); db.commit(); settings=email_settings(); state=db.get(EmailSystemState,"global")
    counts=dict(db.execute(select(OutgoingEmail.status,func.count()).group_by(OutgoingEmail.status)).all())
    accepted_by_provider=dict(db.execute(select(OutgoingEmail.provider, func.count()).where(
        OutgoingEmail.status == "accepted_smtp").group_by(OutgoingEmail.provider)).all())
    since=utcnow()-timedelta(hours=24)
    quota=db.scalar(select(func.coalesce(func.sum(OutgoingEmail.recipient_count),0)).where(
        OutgoingEmail.mode != "simulation",OutgoingEmail.status=="accepted_smtp",OutgoingEmail.accepted_at>=since)) or 0
    return {"mode":settings.mode,"provider":settings.provider,"from_address":settings.from_address or settings.username,
        "smtp_host":settings.host,"smtp_port":settings.port,"starttls":settings.starttls,
        "smtp_configured":settings.smtp_configured,"password_configured":bool(settings.password),
        "gmail_configured":settings.gmail_configured,
        "automation_enabled":settings.automation_enabled,"worker_enabled":settings.worker_enabled,
        "allowed_test_recipient_count":len(settings.allowed_test_recipients),"daily_limit":settings.daily_recipient_limit,
        "messages_per_minute":settings.messages_per_minute,"quota_24h":quota,"counts":counts,
        "accepted_by_provider":accepted_by_provider,
        "suspended":state.suspended,"suspension_reason":state.suspension_reason,
        "worker_id":state.worker_id,"worker_heartbeat_at":state.worker_heartbeat_at.isoformat() if state.worker_heartbeat_at else None,
        "last_smtp_test_at":state.last_smtp_test_at.isoformat() if state.last_smtp_test_at else None,
        "last_smtp_test_ok":state.last_smtp_test_ok,"last_error":state.last_error}


@router.post("/api/email/config/suspend")
def suspend(payload: SuspendIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); state=db.get(EmailSystemState,"global") or EmailSystemState(id="global")
    state.suspended=payload.suspended; state.suspension_reason=payload.reason.strip() if payload.suspended else ""; db.add(state); db.commit()
    return {"suspended":state.suspended,"reason":state.suspension_reason}


@router.post("/api/email/config/test-connection")
def test_connection(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); settings=email_settings(); state=db.get(EmailSystemState,"global") or EmailSystemState(id="global"); db.add(state)
    state.last_smtp_test_at=utcnow()
    if settings.provider == "gmail_api":
        from . import gmail_api
        try:
            gmail_api.check(settings)
            state.last_smtp_test_ok=True; state.last_error=""; db.commit()
            return {"ok":True,"detail":"Jeton OAuth Gmail valide ; aucun email envoyé"}
        except GmailApiError as exc:
            state.last_smtp_test_ok=False; state.last_error="Gmail API indisponible (" + exc.code + ")"; db.commit()
            return {"ok":False,"detail":state.last_error}
    if settings.mode=="simulation" or not settings.smtp_configured:
        state.last_smtp_test_ok=False; state.last_error="SMTP non configuré ou mode simulation"; db.commit()
        return {"ok":False,"detail":state.last_error}
    try:
        with smtplib.SMTP(settings.host,settings.port,timeout=settings.smtp_timeout) as smtp:
            smtp.ehlo()
            if settings.starttls: smtp.starttls(context=ssl.create_default_context()); smtp.ehlo()
            smtp.login(settings.username,settings.password)
        state.last_smtp_test_ok=True; state.last_error=""; db.commit(); return {"ok":True,"detail":"Authentification SMTP réussie avec TLS vérifié"}
    except Exception as exc:
        state.last_smtp_test_ok=False; state.last_error=f"Connexion SMTP refusée ({type(exc).__name__})"; db.commit()
        return {"ok":False,"detail":state.last_error}


@router.post("/api/email/config/test-message", status_code=201)
def test_message(payload: TestMessageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admin(user); address = validate_address(payload.recipient)
    row = create_message(db, idempotency_key=f"manual-test:{user.id}:{uuid.uuid4()}", to=[address], cc=[], bcc=[],
        subject="Test de messagerie FRAMATEX", text_body="Ceci est un message de test demandé explicitement depuis FRAMATEX.",
        status="pending", origin="manual", created_by=user.id)
    db.commit(); return _message(db, row)
