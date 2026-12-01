"""Traduction des événements métier en notifications, sans dépendance à Outlook."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .access_models import LaunchAssignment
from .client_models import ClientAccount, ClientOrderRequest
from .client_workflow_models import ClientOrderLaunch
from .models import Launch, User
from .notification_service import emit_admins, resolve_event, upsert_notification


def _queue_email(db: Session, event_name: str, *, recipient: str, context: dict,
                 event_key: str, client_id: str | None = None, launch_id: str | None = None,
                 recipient_user_id: str | None = None):
    """Ajoute à l'outbox de la transaction courante, sans jamais contacter SMTP."""
    from .email_service import enqueue_automation, ensure_email_defaults
    ensure_email_defaults(db)
    return enqueue_automation(db, event_name, recipients=[recipient], context=context,
                              event_key=event_key, client_id=client_id, launch_id=launch_id,
                              recipient_user_id=recipient_user_id)


def _queue_admin_email(db: Session, event_name: str, *, context: dict, event_key: str,
                       launch_id: str | None = None):
    from .notification_service import admin_ids
    for user_id in admin_ids(db):
        user = db.get(User, user_id)
        _queue_email(db, event_name, recipient=user.email, context=context,
                     event_key=f"{event_key}:{user.id}", launch_id=launch_id,
                     recipient_user_id=user.id)


def account_registered(db: Session, client: ClientAccount):
    emit_admins(db, event_key=f"client-account:{client.id}", kind="client_registration",
                title="Nouvelle inscription Client", message=f"{client.raison_sociale} · {client.client_code}",
                priority="normal", action_required=True, action_label="Examiner le compte",
                target_kind="client_account", target_id=client.id,
                metadata={"client_code": client.client_code, "company": client.raison_sociale})
    _queue_email(db, "client.registration_received", recipient=client.email,
                 context={"client_name": client.raison_sociale},
                 event_key=client.id, client_id=client.id)
    _queue_admin_email(db, "admin.client_registration",
        context={"alert_title": "Nouvelle inscription Client",
                 "alert_message": f"{client.raison_sociale} · {client.client_code}"}, event_key=client.id)


def account_status_changed(db: Session, client: ClientAccount, status: str):
    if status == "active":
        resolve_event(db, recipient_type="internal", event_key=f"client-account:{client.id}")
        upsert_notification(db, recipient_type="client", recipient_id=client.id,
            event_key=f"client-account-activated:{client.id}", kind="account_activated",
            title="Votre compte FRAMATEX est activé", message="Vous pouvez envoyer vos demandes de commande.",
            priority="normal", target_kind="client_account", target_id=client.id)
        _queue_email(db, "client.account_activated", recipient=client.email,
                     context={"client_name": client.raison_sociale},
                     event_key=client.id, client_id=client.id)


def order_status_changed(db: Session, order: ClientOrderRequest, status: str, message: str = ""):
    client = db.get(ClientAccount, order.client_id)
    key = f"client-order:{order.id}"
    details = (f"{client.raison_sociale} · client {client.client_code} · demande {order.request_number} · "
               f"{order.project_name or 'Projet non nommé'} · {order.article} · {order.quantite} pièces · "
               f"souhaitée le {order.date_souhaitee.isoformat()} · reçue le {order.created_at.isoformat()}")
    if status == "submitted":
        emit_admins(db, event_key=key, kind="client_order", title="Nouvelle demande de commande",
                    message=details, priority="high", action_required=True,
                    action_label="Examiner la demande", target_kind="client_order_request", target_id=order.id,
                    metadata={"request_number": order.request_number, "client_code": client.client_code})
        upsert_notification(db, recipient_type="client", recipient_id=client.id,
            event_key=f"client-order-received:{order.id}", kind="order_received",
            title=f"Demande {order.request_number} reçue", message="FRAMATEX va examiner votre demande.",
            priority="normal", target_kind="client_order_request", target_id=order.id)
        _queue_email(db, "client.order_received", recipient=client.email,
                     context={"client_name": client.raison_sociale,
                              "request_number": order.request_number,
                              "project_name": order.project_name or order.article,
                              "date": order.created_at.date().isoformat()},
                     event_key=order.id, client_id=client.id)
        _queue_admin_email(db, "admin.order_received",
            context={"alert_title": "Nouvelle demande de commande", "alert_message": details},
            event_key=order.id)
    elif status == "under_review":
        emit_admins(db, event_key=key, kind="client_order", title="Demande de commande en étude",
                    message=details, priority="high", action_required=True,
                    action_label="Poursuivre le traitement", target_kind="client_order_request", target_id=order.id)
    elif status == "accepted":
        emit_admins(db, event_key=key, kind="client_order", title="Demande acceptée — Dossier Jaune à créer",
                    message=details, priority="high", action_required=True,
                    action_label="Créer le Dossier Jaune", target_kind="client_order_request", target_id=order.id)
        upsert_notification(db, recipient_type="client", recipient_id=client.id,
            event_key=f"client-order-decision:{order.id}", kind="order_accepted",
            title=f"Demande {order.request_number} acceptée", message="Votre Dossier Jaune va être préparé.",
            priority="normal", target_kind="client_order_request", target_id=order.id)
    elif status == "rejected":
        resolve_event(db, recipient_type="internal", event_key=key)
        upsert_notification(db, recipient_type="client", recipient_id=client.id,
            event_key=f"client-order-decision:{order.id}", kind="order_rejected",
            title=f"Demande {order.request_number} refusée",
            message=message.strip() or "Votre demande n’a pas été retenue par FRAMATEX.",
            priority="high", target_kind="client_order_request", target_id=order.id)
        _queue_email(db, "client.order_rejected", recipient=client.email,
                     context={"client_name": client.raison_sociale,
                              "request_number": order.request_number,
                              "rejection_reason": message.strip() or "Demande non retenue"},
                     event_key=order.id, client_id=client.id)


def launch_created_from_order(db: Session, order: ClientOrderRequest, launch: Launch):
    client = db.get(ClientAccount, order.client_id)
    emit_admins(db, event_key=f"client-order:{order.id}", kind="assignment_pending",
                title="Commande acceptée — technicien à affecter",
                message=f"{launch.order_ref or launch.name} · {client.raison_sociale} · quatre sous-dossiers à couvrir.",
                priority="high", action_required=True, action_label="Affecter les techniciens",
                target_kind="launch_assignments", target_id=launch.id, launch_id=launch.id)
    upsert_notification(db, recipient_type="client", recipient_id=client.id,
        event_key=f"client-order-decision:{order.id}", kind="order_accepted",
        title=f"Demande {order.request_number} acceptée",
        message=f"Le Dossier Jaune {launch.order_ref or launch.name} a été créé.",
        priority="normal", target_kind="client_order_request", target_id=order.id)
    _queue_email(db, "client.order_accepted", recipient=client.email,
                 context={"client_name": client.raison_sociale,
                          "order_reference": launch.order_ref or launch.name},
                 event_key=order.id, client_id=client.id, launch_id=launch.id)
    _queue_admin_email(db, "admin.assignment_pending",
        context={"alert_title": "Commande en attente d'affectation",
                 "alert_message": f"{launch.order_ref or launch.name} · {client.raison_sociale}"},
        event_key=order.id, launch_id=launch.id)


def assignments_changed(db: Session, launch: Launch, user: User, folders: dict, *, first: bool):
    names = ", ".join(slug.upper() for slug in ("jaune", "rose", "bleu", "vert") if slug in folders)
    upsert_notification(db, recipient_type="internal", recipient_id=user.id,
        event_key=f"assignment:{launch.id}:{user.id}", kind="assignment" if first else "access_changed",
        title=("Nouvelle commande attribuée" if first else "Habilitations modifiées") +
              f" : {launch.order_ref or launch.name}",
        message=f"Sous-dossiers autorisés : {names or 'aucun'}.", priority="high",
        action_required=False, action_label="Ouvrir la commande",
        target_kind="launch", target_id=launch.id, launch_id=launch.id,
        folder=next(iter(folders), None))
    if folders:
        _queue_email(db, "internal.assignment", recipient=user.email,
                     context={"recipient_name": user.name,
                              "order_reference": launch.order_ref or launch.name,
                              "folders": names}, event_key=f"{launch.id}:{user.id}:{','.join(sorted(folders))}",
                     launch_id=launch.id, recipient_user_id=user.id)


def sync_assignment_action(db: Session, launch: Launch):
    link = db.scalar(select(ClientOrderLaunch).where(ClientOrderLaunch.launch_id == launch.id))
    if not link:
        return
    covered = set(db.scalars(select(LaunchAssignment.folder_slug).where(
        LaunchAssignment.launch_id == launch.id)).all())
    key = f"client-order:{link.order_request_id}"
    if {"jaune", "rose", "bleu", "vert"} <= covered:
        resolve_event(db, recipient_type="internal", event_key=key)
    else:
        order = db.get(ClientOrderRequest, link.order_request_id)
        client = db.get(ClientAccount, order.client_id)
        emit_admins(db, event_key=key, kind="assignment_pending",
                    title="Commande acceptée — technicien à affecter",
                    message=f"{launch.order_ref or launch.name} · {client.raison_sociale} · couverture "
                            f"{len(covered)}/4 sous-dossiers.", priority="high", action_required=True,
                    action_label="Compléter les affectations", target_kind="launch_assignments",
                    target_id=launch.id, launch_id=launch.id)


def client_document_event(db: Session, *, client_id: str, request_id: str, order_id: str,
                          title: str, status: str, message: str = ""):
    key = f"client-document:{request_id}"
    if status in {"requested", "correction_required"}:
        upsert_notification(db, recipient_type="client", recipient_id=client_id, event_key=key,
            kind="document_" + status,
            title="Document complémentaire demandé" if status == "requested" else "Correction demandée",
            message=message or title, priority="high", action_required=True,
            action_label="Déposer le document", target_kind="client_document_request", target_id=request_id)
        client = db.get(ClientAccount, client_id)
        order = db.get(ClientOrderRequest, order_id)
        event_name = "client.document_requested" if status == "requested" else "client.document_correction"
        _queue_email(db, event_name, recipient=client.email,
                     context={"client_name": client.raison_sociale,
                              "request_number": order.request_number if order else "",
                              "document_name": title, "action_expected": message or title,
                              "deadline": ""}, event_key=f"{request_id}:{status}", client_id=client_id)
    elif status == "accepted":
        resolve_event(db, recipient_type="client", event_key=key, recipient_ids=[client_id])
        upsert_notification(db, recipient_type="client", recipient_id=client_id,
            event_key=f"client-document-accepted:{request_id}", kind="document_accepted",
            title="Document accepté", message=title, priority="normal",
            target_kind="client_document_request", target_id=request_id)


def client_document_uploaded(db: Session, *, request_id: str, order_id: str, title: str):
    emit_admins(db, event_key=f"client-document-review:{request_id}", kind="document_validation",
                title="Document client à vérifier", message=title, priority="high",
                action_required=True, action_label="Vérifier le document",
                target_kind="client_document_request", target_id=request_id,
                metadata={"order_request_id": order_id})
    order = db.get(ClientOrderRequest, order_id)
    _queue_admin_email(db, "admin.document_review",
        context={"alert_title": "Document Client à vérifier",
                 "alert_message": f"{title} · demande {order.request_number if order else order_id}"},
        event_key=request_id)


def resolve_client_document_review(db: Session, request_id: str):
    resolve_event(db, recipient_type="internal", event_key=f"client-document-review:{request_id}")

