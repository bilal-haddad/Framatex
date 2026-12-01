"""Espace FRAMATEX : pilotage, recherche et collaboration authentifiés."""
from __future__ import annotations

from datetime import date, datetime, timedelta, time
from typing import Literal
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .access import accessible, must_access
from .core import get_current_user, get_db, utcnow
from .internal_models import ExperienceNote, InternalComment, LaunchOperations
from .workflow_models import ImpactAlert, ImpactRule
from .approval_models import ApprovalRun
from .internal_service import (DOCUMENT_TYPES, FOLDER_LABELS, activity, document_state,
                               launch_summary, visible_launch_count, visible_launch_query,
                               visible_launches)
from .models import AuditEvent, Document, DocumentVersion, Folder, User

router = APIRouter(tags=["Espace FRAMATEX"])


def fold(value) -> str:
    """Recherche insensible à la casse et aux accents (« Écru » = « ecru »)."""
    import unicodedata
    text = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(ch for ch in text if not unicodedata.combining(ch)).casefold().strip()


def guards():
    from .main import must, permitted, audit, admin_only
    return must, permitted, audit, admin_only


class OperationsPayload(BaseModel):
    article: str | None = Field(default=None, max_length=180)
    quantity: int | None = Field(default=None, gt=0, le=10_000_000)
    provisional_ref: str | None = Field(default=None, max_length=100)
    definitive_ref: str | None = Field(default=None, max_length=100)
    responsible_id: str | None = None


class CommentPayload(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def not_blank(cls, value):
        if not value.strip():
            raise ValueError("Commentaire vide")
        return value.strip()


class ExperiencePayload(CommentPayload):
    party_type: Literal["client", "fournisseur", "atelier"]
    party_name: str = Field(min_length=2, max_length=150)
    category: Literal["incident", "qualite", "retard", "documentaire", "retour"] = "retour"


@router.get("/api/workspace/document-types")
def document_types(user: User = Depends(get_current_user)):
    must, permitted, _, _ = guards()
    must(user, "launch.read")
    from .access_control import access_mode
    # Catalogue générique (non confidentiel) : un collaborateur affecté voit les types de tous les sous-dossiers ;
    # le dépôt reste vérifié sur la commande et le sous-dossier.
    scoped = access_mode(user) == "assignments"
    return {slug: {"label": FOLDER_LABELS[slug], "types": types}
            for slug, types in DOCUMENT_TYPES.items() if scoped or permitted(user, "document.read", slug)}


@router.get("/api/workspace/collaborators")
def collaborators(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    must, _, _, _ = guards()
    must(user, "launch.update")
    return [{"id": row.id, "name": row.name} for row in db.scalars(
        select(User).where(User.active.is_(True)).order_by(User.name))]


@router.get("/api/launches/{launch_id}/operations")
def operations(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    must, _, _, _ = guards()
    must(user, "launch.read")
    from .client_workflow import launch_order_out
    return {**launch_summary(db, user, must_access(db, user, launch_id)),
            "client_request": launch_order_out(db, launch_id)}


@router.patch("/api/launches/{launch_id}/operations")
def save_operations(launch_id: str, payload: OperationsPayload,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    must, _, audit, _ = guards()
    must(user, "launch.read")
    must(user, "launch.update")
    launch = must_access(db, user, launch_id)
    values = payload.model_dump(exclude_unset=True)
    if values.get("responsible_id"):
        responsible = db.get(User, values["responsible_id"])
        if not responsible or not responsible.active or not accessible(db, responsible, launch):
            raise HTTPException(422, "Responsable inactif ou sans accès au lancement")
    item = db.get(LaunchOperations, launch_id)
    if not item:
        item = LaunchOperations(launch_id=launch_id)
        db.add(item)
    for key, value in values.items():
        setattr(item, key, value.strip() or None if isinstance(value, str) else value)
    launch.updated_at = utcnow()
    audit(db, user, "launch.operations.update", "launch", launch_id, {"fields": list(values)})
    db.commit()
    return launch_summary(db, user, launch)


@router.get("/api/workspace/launches")
def launches(response: Response, q: str = "", client: str = "", article: str = "", status: str = "",
             completion: str = "", with_alert: bool = False, date_from: date | None = None,
             date_to: date | None = None, limit: int | None = Query(None, ge=1, le=500), offset: int = Query(0, ge=0),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Commandes visibles, filtrées puis paginées (en-tête X-Total-Count).

    Les critères simples (référence, client, article, statut) sont appliqués avant le calcul des
    synthèses : seules les commandes de la page demandée sont évaluées. Les critères qui dépendent de
    la synthèse (complétude, alertes, dates d'activité) exigent l'évaluation de toutes les candidates."""
    must, _, _, _ = guards()
    must(user, "launch.read")
    candidates = visible_launches(db, user)
    ops = {row.launch_id: row for row in db.scalars(select(LaunchOperations).where(
        LaunchOperations.launch_id.in_([launch.id for launch in candidates])))} if candidates else {}

    def cheap(launch):
        o = ops.get(launch.id)
        searchable = " ".join(str(v or "") for v in (launch.name, launch.client_name, launch.order_ref, launch.orli_ref,
                                                     o.article if o else None, o.provisional_ref if o else None, o.definitive_ref if o else None))
        return (q.casefold() in searchable.casefold() and client.casefold() in (launch.client_name or "").casefold()
                and article.casefold() in ((o.article if o else None) or launch.name).casefold()
                and (not status or status == launch.status))
    candidates = [launch for launch in candidates if cheap(launch)]
    needs_summary = bool(completion or with_alert or date_from or date_to)

    def matches(row):
        updated = date.fromisoformat(row["last_activity"][:10])
        return ((not completion or completion == row["completion"]["state"]) and (not with_alert or row["alerts"] > 0)
                and (not date_from or updated >= date_from) and (not date_to or updated <= date_to))
    if needs_summary:
        rows = [row for row in (launch_summary(db, user, launch, light=True) for launch in candidates) if matches(row)]
        total, rows = len(rows), rows[offset:offset + limit] if limit else rows[offset:]
    else:
        total = len(candidates)
        page = candidates[offset:offset + limit] if limit else candidates[offset:]
        rows = [launch_summary(db, user, launch, light=True) for launch in page]
    response.headers["X-Total-Count"] = str(total)
    return rows


class DuplicateReviewPayload(BaseModel):
    sha256: str = Field(min_length=64, max_length=64, pattern="^[0-9a-f]{64}$")
    reason: str = Field(min_length=8, max_length=1000)


@router.get("/api/launches/{launch_id}/duplicates")
def launch_duplicates(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    must, _, _, _ = guards()
    must(user, "launch.read")
    from .duplicates import duplicate_groups
    return duplicate_groups(db, user, must_access(db, user, launch_id))


@router.post("/api/launches/{launch_id}/duplicates/review", status_code=201)
def review_duplicate(launch_id: str, payload: DuplicateReviewPayload,
                     user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Conserver volontairement des pièces identiques : motif obligatoire, décision auditée."""
    import json
    from .completeness_models import DuplicateReview
    from .duplicates import duplicate_groups
    must, _, audit, _ = guards()
    must(user, "launch.read")
    launch = must_access(db, user, launch_id)
    group = next((g for g in duplicate_groups(db, user, launch) if g["sha256"] == payload.sha256), None)
    if not group:
        raise HTTPException(404, "Aucun doublon pour cette empreinte dans ce dossier")
    for folder in {d["folder"] for d in group["documents"]}:
        must(user, "controls.read", folder)
        must(user, "document.review", folder)
    db.add(DuplicateReview(launch_id=launch.id, sha256=payload.sha256, reason=payload.reason.strip(),
                           version_ids=json.dumps([d["version_id"] for d in group["documents"]]), decided_by=user.id))
    audit(db, user, "document.duplicate.review", "launch", launch.id,
          {"sha256": payload.sha256, "documents": [d["document_id"] for d in group["documents"]],
           "reason": payload.reason.strip()})
    db.commit()
    return duplicate_groups(db, user, launch)


@router.get("/api/workspace/dashboard")
def dashboard(month: int | None = Query(None, ge=1, le=12), year: int | None = Query(None, ge=2000, le=2200),
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return dashboard_report(user, db, month=month, year=year)


@router.get('/api/launches/{launch_id}/dashboard')
def order_dashboard(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from .access import must_access
    return dashboard_report(user, db, must_access(db, user, launch_id))


def _dashboard_period(month: int | None, year: int | None):
    """Return the selected calendar month in the application's Casablanca timezone."""
    today = datetime.now(ZoneInfo("Africa/Casablanca")).date()
    if month is None:
        month = today.month
    if year is None:
        year = today.year
    if not 1 <= month <= 12:
        raise HTTPException(422, "Mois invalide")
    start = date(year, month, 1)
    end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
    zone = ZoneInfo("Africa/Casablanca")
    return (start, end, datetime.combine(start, time.min, tzinfo=zone),
            datetime.combine(end, time.min, tzinfo=zone))


def dashboard_report(user, db, launch=None, *, month=None, year=None):
    must, _, _, _ = guards()
    must(user, "launch.read")
    from .workspace_routes import build_priorities
    if launch:
        start_date = end_date = None
        current_launches = [launch]
        carryover_launches = []
        carryover_total = 0
        period_start = period_end = None
    else:
        period_start, period_end, start_dt, end_dt = _dashboard_period(month, year)
        # Calendar filtering happens in PostgreSQL.  Only the selected month is
        # expanded into full dashboard summaries; older active launches are a
        # bounded follow-up section so historical tracking remains visible.
        current_launches = visible_launch_query(db, user, created_from=start_dt, created_before=end_dt)
        carryover_total = visible_launch_count(db, user, created_before=start_dt, active_only=True)
        carryover_launches = visible_launch_query(db, user, created_before=start_dt,
                                                  active_only=True, limit=25)
        start_date, end_date = period_start, period_end
    launches = current_launches
    cache = {}                                      # complétude évaluée une fois par commande
    quality_cache = {}                              # cohérence calculée une fois par commande
    # One set-based lookup replaces the ``LaunchCompleteness`` probe that would
    # otherwise be repeated for every newly created, unconfigured launch.
    from .completeness_models import LaunchCompleteness
    all_launch_ids = [item.id for item in launches + carryover_launches]
    configured_ids = set(db.scalars(select(LaunchCompleteness.launch_id).where(
        LaunchCompleteness.launch_id.in_(all_launch_ids))).all()) if all_launch_ids else set()
    cache["__unconfigured_launches__"] = set(all_launch_ids) - configured_ids
    # Dashboard-only relation prefetch.  These are the same rows previously
    # queried once per launch (operations, documents, alerts, versions and
    # pending approval runs), now loaded in bounded set-based queries.
    from sqlalchemy.orm import selectinload
    related_cache = {"operations": {}, "documents": {}, "alerts": {}, "impact_rules": {},
                     "pending_runs": set(), "requirements": {}, "ambiguities": {},
                     "commitments": {}, "excel_inspections": {}, "audit_by_target": {}}
    if all_launch_ids:
        ops_rows = db.scalars(select(LaunchOperations).where(LaunchOperations.launch_id.in_(all_launch_ids))).all()
        related_cache["operations"] = {row.launch_id: row for row in ops_rows}
        docs = db.scalars(select(Document).join(Folder).options(
            selectinload(Document.versions), selectinload(Document.folder)).where(
                Folder.launch_id.in_(all_launch_ids))).all()
        for doc in docs:
            related_cache["documents"].setdefault(doc.folder.launch_id, []).append(doc)
        alerts = db.scalars(select(ImpactAlert).where(
            ImpactAlert.launch_id.in_(all_launch_ids),
            ImpactAlert.status.in_(["to_review", "action_required"]))).all()
        for alert in alerts:
            related_cache["alerts"].setdefault(alert.launch_id, []).append(alert)
        rule_ids = {row.rule_id for row in alerts}
        if rule_ids:
            related_cache["impact_rules"] = {row.id: row for row in db.scalars(
                select(ImpactRule).where(ImpactRule.id.in_(rule_ids))).all()}
        version_ids = [version.id for doc in docs for version in doc.versions
                       if version.deleted_at is None]
        if version_ids:
            related_cache["pending_runs"] = set(db.scalars(select(ApprovalRun.document_version_id).where(
                ApprovalRun.document_version_id.in_(version_ids), ApprovalRun.status == "pending")))
            from .quality_models import ExcelInspection
            related_cache["excel_inspections"] = {row.document_version_id: row for row in db.scalars(
                select(ExcelInspection).where(ExcelInspection.document_version_id.in_(version_ids))).all()}
        from .spec_models import ClientRequirement, SpecificationAmbiguity
        from .mail_models import EmailCommitment
        for model, key in ((ClientRequirement, "requirements"), (SpecificationAmbiguity, "ambiguities"),
                           (EmailCommitment, "commitments")):
            rows = db.scalars(select(model).where(model.launch_id.in_(all_launch_ids))).all()
            for row in rows:
                related_cache[key].setdefault(row.launch_id, []).append(row)
        audit_targets = set(all_launch_ids)
        audit_targets.update(doc.id for doc in docs)
        audit_targets.update(version.id for doc in docs for version in doc.versions)
        audit_targets.update(row.id for row in alerts)
        if audit_targets:
            for row in db.scalars(select(AuditEvent).where(AuditEvent.target_id.in_(audit_targets))):
                previous = related_cache["audit_by_target"].get(row.target_id)
                if previous is None or row.occurred_at > previous.occurred_at:
                    related_cache["audit_by_target"][row.target_id] = row
    summaries = [launch_summary(db, user, item, cache=cache, quality_cache=quality_cache,
                                related_cache=related_cache) for item in launches]
    carryover_summaries = [launch_summary(db, user, item, cache=cache, quality_cache=quality_cache,
                                          related_cache=related_cache)
                           for item in carryover_launches]
    active = summaries if launch else [row for row in summaries if row["status"] != "Clôturé"]
    carryover_active = [row for row in carryover_summaries if row["status"] != "Clôturé"]
    pending = sum(f.get("pending_validation", 0) for row in active for f in row["folders"])
    missing = [{"launch_id": row["id"], "launch_name": row["name"], "order_ref": row["order_ref"],
                "client_name": row["client_name"], "article": row["article"],
                "folder": f["slug"], **requirement}
               for row in active for f in row["folders"] for requirement in f.get("requirements", [])
               if requirement["status"] == "missing"]
    # Pièces en validation et doublons non examinés : mêmes champs que les manquants.
    pending_items = [{"launch_id": row["id"], "launch_name": row["name"], "order_ref": row["order_ref"],
                      "client_name": row["client_name"], "article": row["article"], "folder": f["slug"],
                      "document_id": requirement["documents"][0]["id"] if requirement["documents"] else None,
                      **requirement}
                     for row in active for f in row["folders"] for requirement in f.get("requirements", [])
                     if requirement["status"] == "pending_validation"]
    from .duplicates import duplicate_groups
    duplicate_items = []
    for dossier, row in zip(launches, summaries):
        if not launch and row["status"] == "Clôturé":
            continue
        from .access_control import launch_scope
        with launch_scope(dossier.id):
            groups = duplicate_groups(db, user, dossier)
        for group in groups:
            if group["reviewed"]:
                continue
            latest = group["documents"][-1]
            duplicate_items.append({"launch_id": row["id"], "launch_name": row["name"], "order_ref": row["order_ref"],
                                    "client_name": row["client_name"], "article": row["article"],
                                    "folder": latest["folder"], "title": latest["title"],
                                    "document_id": latest["document_id"], "sha256": group["sha256"],
                                    "status": "duplicate", "documents": group["documents"]})
    priority_launches = launches + carryover_launches if not launch else None
    priority_report = build_priorities(user, db, launch, cache=cache, quality_cache=quality_cache,
                                       launches=priority_launches, prefetch=related_cache)
    identification_items = [{'launch_id': row['id'], 'launch_name': row['name'], 'order_ref': row['order_ref'],
                             'client_name': row['client_name'], 'article': row['article'],
                             **requirement}
                            for row in active for folder in row['folders'] for requirement in folder.get('requirements', [])
                            if requirement['status'] in {'to_verify', 'incompatible'}]
    return {"kpis": {"active_launches": len(active),
                     "complete_launches": sum(r["completion"]["state"] == "complete" for r in active),
                     "incomplete_launches": sum(r["completion"]["state"] == "incomplete" for r in active),
                     "missing_documents": len(missing), "pending_documents": pending,
                     "alerts": sum(r["alerts"] for r in active),
                     "inconsistencies": sum(len(r["inconsistencies"]) for r in active),
                     "unacknowledged_changes": sum(r["unacknowledged_changes"] for r in active),
                     "duplicate_documents": len(duplicate_items),
                     'identification_documents': len(identification_items),
                     'deposited_documents': sum(f.get('documents', 0) for row in active for f in row['folders']),
                     "unconfigured_launches": sum(r["completion"]["state"] == "unconfigured" for r in active),
                     "partial_launches": sum(r["completion"]["state"] == "partial" for r in active)},
            # Lignes d'exigences déjà ventilées ci-dessus (manquants, validations, types) : non répétées.
            "launches": [{**row, "folders": [{k: v for k, v in f.items() if k != "requirements"} for f in row["folders"]]} for row in summaries],
            "carryover_launches": [{**row, "folders": [{k: v for k, v in f.items() if k != "requirements"} for f in row["folders"]]} for row in carryover_active],
            "carryover_total": carryover_total,
            "period": {"month": start_date.month if start_date else None,
                        "year": start_date.year if start_date else None,
                        "start": start_date.isoformat() if start_date else None,
                        "end": end_date.isoformat() if end_date else None},
            "missing_documents": missing, "priorities": priority_report,
            "pending_validation_documents": pending_items, "duplicate_documents": duplicate_items,
            'identification_documents': identification_items,
            "activity": activity(db, user, launch_id=launch.id if launch else None, limit=12)["items"]}


def readable_version(db, user, version_id):
    must, _, _, _ = guards()
    must(user, "launch.read")
    version = db.get(DocumentVersion, version_id)
    if not version or version.deleted_at is not None or version.document.deleted_at is not None:
        raise HTTPException(404, "Version introuvable")
    doc = version.document
    must_access(db, user, doc.folder.launch_id)
    must(user, "document.read", doc.folder.slug)
    return version


def comment_out(db, item):
    author = db.get(User, item.author_id)
    return {"id": item.id, "version_id": item.document_version_id, "body": item.body,
            "author_id": item.author_id, "author": author.name if author else "Utilisateur",
            "created_at": item.created_at.isoformat()}


def append_comment(db, user, version, body):
    _, _, audit, _ = guards()
    item = InternalComment(document_version_id=version.id, author_id=user.id, body=body.strip())
    db.add(item)
    db.flush()
    audit(db, user, "document.comment", "document_version", version.id, {"comment_id": item.id})
    return item


@router.get("/api/document-versions/{version_id}/comments")
def comments(version_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    readable_version(db, user, version_id)
    return [comment_out(db, row) for row in db.scalars(select(InternalComment).where(
        InternalComment.document_version_id == version_id).order_by(InternalComment.created_at))]


@router.post("/api/document-versions/{version_id}/comments", status_code=201)
def post_comment(version_id: str, payload: CommentPayload,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    must, _, _, _ = guards()
    version = readable_version(db, user, version_id)
    must(user, "document.comment", version.document.folder.slug)
    item = append_comment(db, user, version, payload.body)
    version.document.folder.launch.updated_at = utcnow()
    db.commit()
    return comment_out(db, item)


def launch_index(db, launch_rows: dict):
    """Texte de recherche de chaque commande autorisée, calculé une seule fois (fiche complète,
    N° client du compte rattaché, N° de demande Client) ; insensible à la casse et aux accents."""
    from .client_models import ClientAccount, ClientOrderRequest
    from .client_workflow_models import ClientOrderLaunch
    ops_rows = {row.launch_id: row for row in db.scalars(select(LaunchOperations).where(LaunchOperations.launch_id.in_(list(launch_rows))))} if launch_rows else {}
    accounts = {row.id: row for row in db.scalars(select(ClientAccount).where(ClientAccount.id.in_(
        [o.client_account_id for o in ops_rows.values() if o.client_account_id])))} if ops_rows else {}
    requests = {link.launch_id: number for link, number in db.execute(select(ClientOrderLaunch, ClientOrderRequest.request_number).join(
        ClientOrderRequest, ClientOrderRequest.id == ClientOrderLaunch.order_request_id).where(ClientOrderLaunch.launch_id.in_(list(launch_rows))))} if launch_rows else {}
    launch_text, launch_info = {}, {}
    for lid, launch in launch_rows.items():
        ops = ops_rows.get(lid)
        account = accounts.get(ops.client_account_id) if ops and ops.client_account_id else None
        values = (launch.name, launch.order_ref, launch.orli_ref, launch.client_name, requests.get(lid),
                  account.client_code if account else None, account.raison_sociale if account else None,
                  *((ops.article, ops.provisional_ref, ops.definitive_ref, ops.workshop, ops.color, ops.of_number,
                     ops.invoice_ref, ops.client_order_ref, ops.description) if ops else ()))
        launch_text[lid] = fold(" ".join(str(v) for v in values if v))
        launch_info[lid] = {"client_code": account.client_code if account else None, "request_number": requests.get(lid),
                            "article": ops.article if ops else None, "workshop": ops.workshop if ops else None,
                            "color": ops.color if ops else None, "of_number": ops.of_number if ops else None,
                            "invoice_ref": ops.invoice_ref if ops else None}
    return launch_text, launch_info


@router.get("/api/workspace/my-launches")
def my_launches(q: str = Query("", max_length=200), folder: Literal["", "jaune", "rose", "bleu", "vert"] = "",
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Recherche « Mes commandes / Mes sous-dossiers » : même index que la recherche documentaire
    (commande, N° client, client, article, atelier, couleur, N° OF, références de documents),
    limitée aux sous-dossiers que l'utilisateur peut consulter. Une requête vide liste toutes ses
    commandes (avec le filtre de sous-dossier éventuel). Aucune information d'un sous-dossier non
    autorisé n'intervient : ni dans la correspondance, ni dans le résultat."""
    must, _, _, _ = guards()
    must(user, "launch.read")
    from .access_control import can
    from .active_documents import active_versions
    from .document_search import search_content
    from .models import Folder
    launch_rows = {row.id: row for row in visible_launches(db, user)}
    readable = {lid: [slug for slug in ("jaune", "rose", "bleu", "vert") if can(user, "document.read", slug, lid)] for lid in launch_rows}
    readable = {lid: [slug for slug in slugs if not folder or slug == folder] for lid, slugs in readable.items()}
    launch_rows = {lid: row for lid, row in launch_rows.items() if readable[lid]}
    launch_text, launch_info = launch_index(db, launch_rows)
    needle = fold(q)
    content_matches = search_content(db, q) if q.strip() else {}
    hits = {}                                   # commande → {sous-dossier: [références trouvées]}
    if needle and launch_rows:
        from sqlalchemy.orm import selectinload
        documents = db.execute(select(Document, Folder).join(Folder).options(selectinload(Document.versions)).where(
            Folder.launch_id.in_(list(launch_rows)), Document.deleted_at.is_(None))).all()
        for document, folder_row in documents:
            lid, slug = folder_row.launch_id, folder_row.slug
            if slug not in readable[lid]:
                continue                        # sous-dossier non autorisé : jamais consulté
            versions = active_versions(document)
            text = fold(" ".join([document.title, document.doc_type, *(v.original_name for v in versions)]))
            if needle in text or any(v.id in content_matches for v in versions):
                hits.setdefault(lid, {}).setdefault(slug, []).append(document.title)
    rows = []
    for lid, launch in launch_rows.items():
        by_order = not needle or needle in launch_text[lid]
        if not by_order and lid not in hits:
            continue
        found = hits.get(lid, {})
        rows.append({"launch_id": lid, "name": launch.name, "order_ref": launch.order_ref, "client_name": launch.client_name,
                     **launch_info[lid], "matched_on": "commande" if by_order else "document",
                     "folders": [{"slug": slug, "documents": found.get(slug, [])[:5]} for slug in readable[lid]
                                 if by_order or slug in found]})
    return {"query": q, "folder": folder or None, "total": len(rows), "items": rows[:200]}


@router.get("/api/workspace/search")
def search(q: str = "", folder: str = "", doc_type: str = "", launch_id: str = "",
           date_from: date | None = None, date_to: date | None = None,
           limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    must, permitted, _, _ = guards()
    must(user, "launch.read")
    launch_rows = {row.id: row for row in visible_launches(db, user)}
    results = []
    from .document_search import search_content
    from .access_control import can
    needle = fold(q)
    content_matches = search_content(db, q) if q.strip() else {}
    launch_text, launch_info = launch_index(db, launch_rows)
    matched_launches = [{"launch_id": lid, "name": launch_rows[lid].name, "order_ref": launch_rows[lid].order_ref,
                         "client_name": launch_rows[lid].client_name, **launch_info[lid]}
                        for lid in launch_rows if needle and needle in launch_text[lid] and (not launch_id or lid == launch_id)]
    # Une seule requête jointe, filtrée en SQL (commandes visibles, éléments actifs, sous-dossier,
    # commande) : plus de chargement paresseux du document et du sous-dossier pour chaque version.
    from .models import Folder
    query = (select(DocumentVersion, Document, Folder).join(Document, DocumentVersion.document_id == Document.id)
             .join(Folder, Document.folder_id == Folder.id)
             .where(Folder.launch_id.in_(list(launch_rows)), Document.deleted_at.is_(None), DocumentVersion.deleted_at.is_(None))
             .order_by(DocumentVersion.created_at.desc()))
    if folder:
        query = query.where(Folder.slug == folder)
    if launch_id:
        query = query.where(Folder.launch_id == launch_id)
    readable = {}
    for version, document, folder_row in (db.execute(query).all() if launch_rows else []):
        launch = launch_rows[folder_row.launch_id]
        key = (launch.id, folder_row.slug)
        if key not in readable:
            readable[key] = can(user, "document.read", folder_row.slug, launch.id)
        if not readable[key]:
            continue
        if doc_type and fold(doc_type) not in fold(document.doc_type):
            continue
        day = version.created_at.date()
        if date_from and day < date_from or date_to and day > date_to:
            continue
        if needle and needle not in launch_text[launch.id] and version.id not in content_matches and needle not in fold(
                " ".join(str(value or "") for value in (document.title, document.doc_type, version.original_name, version.sha256))):
            continue
        results.append((launch, document, version))
    # Détails coûteux (auteur, état documentaire) calculés pour la seule page renvoyée.
    page = []
    for launch, document, version in results[offset:offset + limit]:
        uploader = db.get(User, version.uploaded_by)
        page.append({"launch_id": launch.id, "launch_name": launch.name, "order_ref": launch.order_ref,
                        "client_name": launch.client_name, "document_id": document.id, "title": document.title,
                        "doc_type": document.doc_type, "folder": document.folder.slug,
                        "version_id": version.id, "version": version.number,
                        "is_current": version.number == max(v.number for v in document.versions if v.deleted_at is None),
                        "original_name": version.original_name, "size": version.size, "sha256": version.sha256,
                        "created_at": version.created_at.isoformat(), "uploader": uploader.name if uploader else None,
                        "content_excerpt": content_matches.get(version.id),
                        "status": document_state(db, document, version), **{k: launch_info[launch.id][k] for k in ("client_code",)}})
    return {"total": len(results), "items": page, "offset": offset, "limit": limit,
            "launches": matched_launches[:50], "launches_total": len(matched_launches)}


@router.get("/api/workspace/activity")
def audit_activity(launch_id: str | None = None, document_id: str | None = None,
                   actor_id: str | None = None, action: str | None = None,
                   date_from: date | None = None, date_to: date | None = None,
                   limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0),
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    must, _, _, _ = guards()
    must(user, "audit.read")
    must(user, "launch.read")
    return activity(db, user, launch_id=launch_id, document_id=document_id, actor_id=actor_id,
                    action_filter=action, date_from=date_from,
                    date_to=date_to + timedelta(days=1) if date_to else None,
                    limit=limit, offset=offset, include_global=True)


@router.get("/api/launches/{launch_id}/experience-notes")
def notes(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from .business_memory_routes import note_visible
    must, _, _, _ = guards()
    must(user, "launch.read")
    must_access(db, user, launch_id)
    must(user, "document.read", "jaune")
    return [note_out(db, row) for row in db.scalars(select(ExperienceNote).where(
        ExperienceNote.launch_id == launch_id).order_by(ExperienceNote.created_at.desc())) if note_visible(db, user, row)]


def note_out(db, row):
    author = db.get(User, row.author_id)
    return {"id": row.id, "launch_id": row.launch_id, "party_type": row.party_type,
            "party_name": row.party_name, "category": row.category, "body": row.body,
            "author": author.name if author else "Utilisateur", "created_at": row.created_at.isoformat()}


@router.post("/api/launches/{launch_id}/experience-notes", status_code=201)
def create_note(launch_id: str, payload: ExperiencePayload,
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    must, _, audit, _ = guards()
    must(user, "launch.read")
    launch = must_access(db, user, launch_id)
    must(user, "document.read", "jaune")
    must(user, "document.write", "jaune")
    if not payload.party_name.strip():
        raise HTTPException(422, "Nom requis")
    row = ExperienceNote(launch_id=launch_id, folder_slug='jaune', author_id=user.id,
                         **payload.model_dump(exclude={"party_name"}), party_name=payload.party_name.strip())
    db.add(row)
    db.flush()
    # Ne pas recopier le texte sensible dans une vue d'audit agrégée.
    audit(db, user, "experience.note.create", "launch", launch_id, {"note_id": row.id})
    launch.updated_at = utcnow()
    db.commit()
    return note_out(db, row)


@router.get("/api/workspace/experience")
def experience(party_type: str = "", q: str = "", user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    must, permitted, _, _ = guards()
    must(user, "launch.read")
    from .access_control import access_mode, can
    from .business_memory_routes import note_visible
    if access_mode(user) != "assignments":
        must(user, "document.read", "jaune")
    # Mémoire atelier liée au sous-dossier jaune : commandes où ce sous-dossier est consultable.
    allowed = {launch.id for launch in visible_launches(db, user) if can(user, "document.read", "jaune", launch.id)}
    if not allowed and access_mode(user) == "assignments":
        raise HTTPException(403, "Accès interdit : habilitation insuffisante")
    return [note_out(db, row) for row in db.scalars(select(ExperienceNote).order_by(ExperienceNote.created_at.desc()))
            if row.launch_id in allowed and note_visible(db, user, row) and (not party_type or row.party_type == party_type)
            and q.casefold() in (row.party_name + " " + row.body).casefold()]


@router.get("/api/admin/client-order-requests")
def client_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, _, _, admin_only = guards()
    admin_only(user)
    from .client_models import ClientOrderRequest
    from .client_routes import order_out, client_out
    return [{**order_out(row), "client": client_out(row.client)} for row in db.scalars(
        select(ClientOrderRequest).order_by(ClientOrderRequest.created_at.desc()))]


@router.get("/api/admin/client-order-requests/{request_id}")
def client_request(request_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, _, _, admin_only = guards()
    admin_only(user)
    from .client_models import ClientOrderRequest
    from .client_routes import order_out, client_out
    row = db.get(ClientOrderRequest, request_id)
    if not row:
        raise HTTPException(404, "Demande client introuvable")
    from .client_workflow import order_launch_out
    return {**order_out(row, include_documents=True), "client": client_out(row.client),
            "launch": order_launch_out(db, row)}


@router.get("/api/admin/client-order-requests/{request_id}/documents/{document_id}/versions/{number}/download")
def client_attachment(request_id: str, document_id: str, number: int,
                      user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, _, audit, admin_only = guards()
    admin_only(user)
    from .client_models import ClientOrderDocument, ClientOrderDocumentVersion
    from .client_routes import CLIENT_STORAGE
    version = db.scalar(select(ClientOrderDocumentVersion).join(ClientOrderDocument).where(
        ClientOrderDocument.order_request_id == request_id, ClientOrderDocument.id == document_id,
        ClientOrderDocumentVersion.number == number))
    if not version:
        raise HTTPException(404, "Pièce client introuvable")
    from . import blob_backend
    path = blob_backend.resolve(CLIENT_STORAGE, version.disk_name)
    if not path.is_file():
        raise HTTPException(503, "Fichier client indisponible")
    audit(db, user, "client.attachment.internal_download", "client_order_document", document_id,
          {"request_id": request_id, "version": number})
    db.commit()
    return FileResponse(path, filename=version.original_name, media_type="application/octet-stream")
