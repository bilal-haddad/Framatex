"""MVP 0.9 — priorités métier explicables et FAQ intelligente à règles fixes.

Pas de génération non vérifiée, de chargement de contenu de fichiers ni d'accès aux
données sans les permissions que le serveur vérifie déjà. Les actions sont des liens internes.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import os
import re
import unicodedata

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .core import get_db, get_current_user
from .models import Document, DocumentVersion, Folder, Launch, User
from .document_intake_models import DocumentIdentification
from .completeness import evaluate
from .workflow_models import ImpactAlert, ImpactRule
from .spec_models import ClientRequirement, SpecificationAmbiguity
from .mail_models import EmailCommitment
from .spec_routes import _req_output, _amb_output

router = APIRouter(tags=["0.9 — Pilotage et aide"])


def deps():
    from .main import must, permitted
    return must, permitted


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(c for c in value if not unicodedata.combining(c))


def _source_folder(db: Session, version_id: str | None) -> str | None:
    version = db.get(DocumentVersion, version_id) if version_id else None
    return version.document.folder.slug if version else None


def _add(out: list, launch: Launch, *, kind: str, title: str, description: str, rank: int,
         area: str, action: str, item_id: str, deadline: str | None = None,
         folder: str | None = None, document_id: str | None = None, version_id: str | None = None):
    out.append({"id": f"{kind}:{item_id}", "launch_id": launch.id,
                "launch_name": launch.name, "kind": kind, "title": title,
                "description": description, "rank": rank,
                "priority": ("urgent" if rank == 0 else "high" if rank == 1 else "normal"),
                "priority_reason": ("Échéance dépassée" if rank == 0 else
                    "Vérification documentaire ou métier requise" if rank == 1 else
                    "Action à suivre"),
                "area": area, "action": action, "deadline": deadline,
                "folder": folder, "document_id": document_id, "version_id": version_id})


def _contextual_verification_items(db, user, launches, permitted):
    """One bounded query for document-agent findings visible to this user.

    Findings remain recommendations stored with their version; this function only
    exposes those already readable in the matching folder to the dashboard/chatbot.
    """
    if not launches:
        return []
    ids = [launch.id for launch in launches]
    latest = (select(func.max(DocumentVersion.number)).where(
        DocumentVersion.document_id == Document.id, DocumentVersion.deleted_at.is_(None)
    ).correlate(Document).scalar_subquery())
    rows = db.execute(select(DocumentIdentification, DocumentVersion, Document, Folder, Launch).join(
        DocumentVersion, DocumentVersion.id == DocumentIdentification.version_id).join(
        Document, Document.id == DocumentVersion.document_id).join(Folder, Folder.id == Document.folder_id).join(
        Launch, Launch.id == Folder.launch_id).where(Folder.launch_id.in_(ids),
        Document.deleted_at.is_(None), DocumentVersion.deleted_at.is_(None),
        DocumentVersion.number == latest)).all()
    items = []
    for identification, version, document, folder, launch in rows:
        from .access_control import launch_scope
        with launch_scope(launch.id):
            allowed = (permitted(user, "document.read", folder.slug)
                       and permitted(user, "controls.read", folder.slug))
        if not allowed:
            continue
        verification = (identification.analysis or {}).get("verification") or {}
        for finding in verification.get("findings", []):
            if finding.get("level") not in {"critical", "warning"}:
                continue
            _add(items, launch, kind="contextual_verification",
                 title="Contrôle documentaire : " + finding.get("title", "vérification requise"),
                 description=(finding.get("recommendation") or "Relire le document source.")[:210],
                 rank=1, area="documents", action="open_launch", item_id=f"{version.id}:{finding.get('code', 'review')}",
                 folder=folder.slug, document_id=document.id, version_id=version.id)
    return items


@router.get("/api/workspace/priorities")
def priorities(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_priorities(user, db)


@router.get("/api/assistant/status")
def assistant_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """État explicite des assistants : aucune simulation n'est présentée comme Gemini."""
    deps()[0](user, "launch.read")
    from . import assistant_gemini
    active = assistant_gemini.enabled()
    return {
        "chatbot": {"provider": "gemini" if active else "local", "status": "active" if active else "fallback_local"},
        "navigation": {"provider": "gemini" if active else "local", "status": "active" if active else "fallback_local"},
        "document_review": {"provider": "gemini_multimodal" if assistant_gemini.document_enabled() else "local",
                            "status": "active" if assistant_gemini.document_enabled() else "fallback_local"},
        "notice": "Les résultats locaux restent disponibles et les données sont filtrées par habilitation.",
    }


def build_priorities(user, db, launch=None, cache=None, quality_cache=None, launches=None, prefetch=None):
    """Liste consolidée, seulement des éléments dont les sources sont lisibles.

    Priorités déterministes : 0 échéance dépassée, 1 anomalie/action à traiter,
    2 engagement à échéance future proche. Pas de score arbitraire ni d'automatisation.
    """
    must, permitted = deps()
    must(user, "launch.read")
    today = datetime.now(ZoneInfo("Africa/Casablanca")).date()
    horizon = today + timedelta(days=7)
    from .access import visible
    # ``launches`` is supplied by the month-scoped dashboard so the expensive
    # priority engines never scan historical rows that are not in the current
    # view.  The standalone endpoint keeps the previous all-visible behaviour.
    launches = [launch] if launch else (list(launches) if launches is not None else
                                        visible(db, user, db.scalars(select(Launch).order_by(Launch.created_at.desc())).all()))
    items = []
    visible_launches = launches if launch else [l for l in launches if l.status != "Clôturé"]
    for launch in visible_launches:
        # Habilitations par commande : chaque priorité est évaluée sur sa propre commande.
        from .access_control import launch_scope
        with launch_scope(launch.id):
            report = cache[launch.id] if cache is not None and launch.id in cache else evaluate(db, launch, user, permitted)
            for row in report.get("rows", []):
                labels = {'missing': ('missing', 'Pièce manquante'), 'pending_validation': ('validation', 'Validation à obtenir'),
                          'to_verify': ('identification', 'Type à vérifier'), 'incompatible': ('identification', 'Type incompatible')}
                if row['status'] not in labels:
                    continue
                kind, label = labels[row['status']]
                _add(items, launch, kind=kind,
                     title=f'{label} : {row["title"]}',
                     description=f"Sous-dossier {row['folder'].capitalize()} · {row['document_type']}",
                     rank=1, area="documents", action="open_launch", item_id=row["id"],
                     folder=row["folder"], document_id=row["documents"][0]["id"] if row["documents"] else None)
            alerts = (prefetch.get("alerts", {}).get(launch.id, []) if prefetch is not None else
                      db.scalars(select(ImpactAlert).where(ImpactAlert.launch_id == launch.id,
                                                            ImpactAlert.status.in_(["to_review", "action_required"]))).all())
            for alert in alerts:
                rule = db.get(ImpactRule, alert.rule_id)
                if not rule or not all(permitted(user, action, folder)
                                       for folder in (rule.source_folder, rule.target_folder)
                                       for action in ("document.read", "controls.read")):
                    continue
                _add(items, launch, kind="impact", title="Modification à examiner : " + rule.name,
                     description=rule.instruction[:210], rank=1, area="workflow",
                     action="open_launch", item_id=alert.id, folder=rule.target_folder,
                     version_id=alert.source_ref_id if rule.source_kind == "document" else None)
            requirements = (prefetch.get("requirements", {}).get(launch.id, []) if prefetch is not None else
                            db.scalars(select(ClientRequirement).where(ClientRequirement.launch_id == launch.id)).all())
            for req in requirements:
                source_folder = _source_folder(db, req.source_version_id)
                evidence_folder = _source_folder(db, req.evidence_version_id)
                if not source_folder or not permitted(user,"document.read",source_folder):
                    continue
                if req.evidence_version_id and (not evidence_folder or not permitted(user,"document.read",evidence_folder)):
                    continue
                state = _req_output(db, req, user)["state"]
                if state == "verified":
                    continue
                _add(items, launch, kind="requirement", title="Exigence à vérifier : " + req.title,
                     description={"uncovered":"Justificatif absent", "to_verify":"Preuve à examiner",
                                  "source_changed":"Document source modifié", "evidence_changed":"Preuve remplacée"}.get(state,"À examiner"),
                     rank=1, area="spec", action="open_launch", item_id=req.id)
            ambiguities = (prefetch.get("ambiguities", {}).get(launch.id, []) if prefetch is not None else
                           db.scalars(select(SpecificationAmbiguity).where(SpecificationAmbiguity.launch_id == launch.id)).all())
            for amb in ambiguities:
                source_folder = _source_folder(db, amb.source_version_id)
                clarification_folder = _source_folder(db, amb.clarification_version_id)
                if not source_folder or not permitted(user,"document.read",source_folder):
                    continue
                if amb.clarification_version_id and (not clarification_folder or not permitted(user,"document.read",clarification_folder)):
                    continue
                state = _amb_output(db,amb,user)["status"]
                if state not in ("open", "source_changed"):
                    continue
                _add(items, launch, kind="ambiguity", title="Clarification requise",
                     description=amb.question[:210], rank=1, area="spec", action="open_launch", item_id=amb.id)
            if permitted(user,"document.read","rose"):
                commitments = (prefetch.get("commitments", {}).get(launch.id, []) if prefetch is not None else
                               db.scalars(select(EmailCommitment).where(
                                   EmailCommitment.launch_id == launch.id,
                                   EmailCommitment.status.in_(["pending", "postponed"]))).all())
                for commitment in commitments:
                    if not commitment.due_date:
                        continue  # Date inconnue : ne pas inventer d'urgence.
                    try:
                        due = datetime.strptime(commitment.due_date, "%Y-%m-%d").date()
                    except ValueError:
                        continue
                    if due > horizon:
                        continue
                    overdue = due < today
                    _add(items, launch, kind="commitment", title=commitment.description[:120],
                         description=f"Engagement {('en retard' if overdue else 'à suivre')} · {commitment.responsible[:100]}",
                         rank=0 if overdue else 2, area="mail", action="open_launch",
                         item_id=commitment.id, deadline=commitment.due_date)
    from .internal_service import extra_actions
    items.extend(_contextual_verification_items(db, user, visible_launches, permitted))
    items.extend(extra_actions(db, user, visible_launches, quality_cache=quality_cache, related_cache=prefetch))
    items.sort(key=lambda row: (row["rank"], row["deadline"] or "9999-12-31",
                                row["launch_name"].casefold(),row["id"]))
    counts = {"urgent":sum(i["priority"] == "urgent" for i in items),
              "high":sum(i["priority"] == "high" for i in items),
              "normal":sum(i["priority"] == "normal" for i in items)}
    return {"total":len(items), "counts":counts, "items":items[:100],
            "truncated":len(items)>100,"launches_considered":len(visible_launches),
            "method":"Urgent : engagement dépassé ; prioritaire : écart ou vérification ; à suivre : échéance dans 7 jours.",
            "as_of":today.isoformat()}


class GuideRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    launch_id: str | None = Field(default=None, max_length=36)


class FAQRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    launch_id: str | None = Field(default=None, max_length=36)


def _faq_visible_entries(user, db, launch_id: str | None = None):
    """Filter knowledge passages with the same server-side controls as screens."""
    from .access_control import FOLDERS, access_mode, can, is_admin
    from .faq_knowledge import FAQ_ENTRIES
    from .access_models import LaunchAssignment

    if launch_id:
        from .access import must_access
        must_access(db, user, launch_id)
    assigned_ids = []
    if access_mode(user) == "assignments" and not launch_id:
        assigned_ids = list(db.scalars(select(LaunchAssignment.launch_id).where(LaunchAssignment.user_id == user.id)))

    def can_entry(entry):
        if entry.permission == "admin":
            return is_admin(user)
        if entry.folder in FOLDERS:
            if launch_id:
                return can(user, "document.read", entry.folder, launch_id)
            return can(user, "document.read", entry.folder) or any(
                can(user, "document.read", entry.folder, candidate) for candidate in assigned_ids)
        if entry.permission == "document.read":
            if launch_id:
                return any(can(user, "document.read", folder, launch_id) for folder in FOLDERS)
            return can(user, "document.read") or any(
                can(user, "document.read", folder, candidate)
                for candidate in assigned_ids for folder in FOLDERS)
        return can(user, entry.permission, None, launch_id) or (not launch_id and can(user, entry.permission))

    return tuple(entry for entry in FAQ_ENTRIES if can_entry(entry))


@router.get("/api/assistant/faq/catalog")
def faq_catalog(query: str = "", category: str = "", launch_id: str | None = None,
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return only FAQ questions relevant to the authenticated user's scope."""
    deps()[0](user, "launch.read")
    from .faq_knowledge import categories, search
    entries = _faq_visible_entries(user, db, launch_id)
    if category:
        entries = tuple(entry for entry in entries if entry.category == category)
    if query.strip():
        ranked = search(query, entries)
        questions = [{"id": entry.id, "category": entry.category, "category_label": entry.category_label,
                      "question": entry.question, "score": round(score, 3)} for score, entry in ranked[:12]]
    else:
        questions = [{"id": entry.id, "category": entry.category, "category_label": entry.category_label,
                      "question": entry.question} for entry in entries]
    return {"categories": categories(entries), "questions": questions,
            "source": "FAQ intelligente · base locale vérifiée", "retrieved_passages": len(questions)}


@router.post("/api/assistant/faq")
def faq_answer(payload: FAQRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Answer a procedure question from retrieved, permission-filtered passages."""
    deps()[0](user, "launch.read")
    from .faq_knowledge import complexity, response, search
    entries = _faq_visible_entries(user, db, payload.launch_id)
    ranked = search(payload.question, entries)
    gemini_meta = {"called": False, "reason": "local_first"}
    # Gemini is an opt-in reranker for genuinely complex FAQ questions. It only
    # receives the eight locally retrieved passages and can return their IDs;
    # the final wording, destination and permissions remain local and verified.
    if (complexity(payload.question) == "complex"
            and os.getenv("FRAMATEX_FAQ_GEMINI_RANKING", "0") == "1"):
        from . import assistant_gemini
        if assistant_gemini.enabled() and ranked:
            candidates = [{"id": f"KB-{entry.id}", "fact": entry.answer, "topic": entry.category_label}
                          for _, entry in ranked[:8]]
            try:
                ranking = assistant_gemini.answer(payload.question, candidates)
                order = {item: index for index, item in enumerate(dict.fromkeys(ranking.citations))}
                allowed = {item["id"] for item in candidates}
                if order and set(order) <= allowed:
                    ranked = sorted(ranked, key=lambda item: order.get(f"KB-{item[1].id}", len(order)))
                    gemini_meta = {"called": True, "mode": "bounded_rerank", "passages": len(candidates),
                                   "estimated_input_tokens": sum(len(item["fact"].split()) for item in candidates) // 4}
            except assistant_gemini.GeminiUnavailable:
                gemini_meta = {"called": False, "reason": "unavailable"}
    result = response(payload.question, entries, ranked_override=ranked)
    result["gemini"] = gemini_meta
    if payload.launch_id:
        result["context_launch_id"] = payload.launch_id
        for citation in result.get("citations", ()):
            citation["launch_id"] = payload.launch_id
    return result


GUIDES = (
    ("mail", ("email", "courriel", "engagement", "messagerie"), "Emails et engagements",
     "Ouvrez le dossier de lancement, puis la rubrique Emails et engagements. Importez un .eml dans le dossier Rose ; toute proposition d'engagement doit être confirmée.", "document.read", "rose"),
    ("spec", ("exigence", "ambiguite", "clarification", "specification", "client technique"), "Exigences et clarifications",
     "Ouvrez le dossier de lancement, puis Exigences et clarifications. La présence d'une preuve ne vaut pas validation automatique.", "document.read", "jaune"),
    ("workflow", ("validation", "impact", "modification", "historique", "version"), "Versions et décisions",
     "Ouvrez le dossier concerné, puis Versions et décisions pour examiner les changements et leur prise en compte.", "document.read", None),
    ("documents", ("retrouver une piece", "retrouver un document", "deposer", "depot", "ajouter un document", "facture", "bon de livraison", "qr code", "scanner", "document"), "Dépôt et recherche documentaire",
     "Dans Dossiers jaunes, ouvrez un lancement et choisissez le sous-dossier jaune, rose, bleu ou vert. Le QR code ne donne jamais d'accès sans connexion.", "document.read", None),
    ("priorities", ("priorite", "urgence", "tache", "action", "tableau de bord", "retard"), "Actions prioritaires",
     "La vue d'ensemble présente les actions issues des règles documentaires, alertes de modification, exigences, ambiguïtés et échéances d'engagement. Les priorités ne sont pas des décisions automatiques.", "launch.read", None),
    ("launches", ("creer un dossier", "ouvrir un dossier", "lancement", "orli", "commande"), "Dossiers de lancement",
     "Dans Dossiers jaunes, créez un lancement même sans numéro ORLI. Son identifiant interne est indépendant de l'ERP.", "launch.read", None),
    ("admin", ("role", "utilisateur", "permission", "habilitation", "administration"), "Administration",
     "La rubrique Administration permet de gérer les comptes et les rôles ; seuls les administrateurs peuvent y accéder.", "admin", None),
)

@router.post("/api/assistant/guide")
def guide(payload: GuideRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Guide local vérifié, avec classification Gemini facultative et bornée."""
    must, permitted = deps()
    must(user, "launch.read")
    launch = None
    if payload.launch_id:
        from .access import must_access
        launch = must_access(db, user, payload.launch_id)
    from .access_control import access_mode, can
    from .access_models import LaunchAssignment
    if launch is None and access_mode(user) == "assignments":
        assigned_ids = set(db.scalars(select(LaunchAssignment.launch_id).where(LaunchAssignment.user_id == user.id)))
    else:
        assigned_ids = set()

    def permitted(u, action, folder=None):
        # Habilitations : la commande demandée, sinon au moins une commande affectée.
        if launch is not None:
            return can(u, action, folder, launch.id)
        return can(u, action, folder) or bool(folder) and any(can(u, action, folder, lid) for lid in assigned_ids)

    phrase = _normalize(payload.question)
    navigation_folder = None
    navigation_source = "FAQ intelligente · règles locales vérifiées"
    if "memoire metier" in phrase and can(user, "launch.read"):
        return {"title": "Mémoire métier",
                "answer": "Ouvrez Mémoire métier pour consulter les retours d’expérience et les fiches partenaires. Filtrez par commande pour retrouver les notes et leurs justificatifs.",
                "destination": "experience", "launch_id": None, "area": None,
                "folder": None, "requires_human_action": True, "source": "FAQ intelligente · règles locales vérifiées"}
    hits = [g for g in GUIDES if any(term in phrase for term in g[1])]
    if not hits:
        # Gemini ne fabrique jamais une destination : il ne peut sélectionner
        # qu'une rubrique déjà décrite dans GUIDES. La FAQ locale reste le
        # repli si la clé est absente ou si le fournisseur échoue.
        try:
            from . import assistant_gemini
            if assistant_gemini.enabled():
                db.commit()
                intent = assistant_gemini.navigate(payload.question)
                if intent.area == "memory" and can(user, "launch.read"):
                    return {"title": "Mémoire métier", "answer": "Ouvrez Mémoire métier pour consulter les retours d’expérience et les fiches partenaires.",
                            "destination": "experience", "launch_id": None, "area": None, "folder": None,
                            "requires_human_action": True, "source": "FAQ intelligente · Gemini + route vérifiée"}
                hits = [g for g in GUIDES if g[0] == intent.area]
                navigation_folder = intent.folder
                navigation_source = "FAQ intelligente · Gemini + route vérifiée"
        except Exception:
            # L'indisponibilité d'un fournisseur ne doit pas dégrader l'aide locale.
            hits = []
    for area, _, title, answer, permission, folder in hits:
        if permission == "admin":
            from .main import is_admin
            if not is_admin(user):
                continue
        elif folder:
            if not permitted(user, permission, folder):
                continue
        elif permission == "document.read":
            if not any(permitted(user, "document.read", slug) for slug in ("jaune", "rose", "bleu", "vert")):
                continue
        elif not permitted(user, permission):
            continue
        if area == "documents":
            if "facture" in phrase and not permitted(user,"document.read","vert"):
                continue
            if "livraison" in phrase and not permitted(user,"document.read","rose"):
                continue
            if "facture" in phrase and permitted(user,"document.read","vert"):
                answer = "Les factures Framatex sont classées dans le sous-dossier vert du lancement. Ouvrez ce dossier pour déposer ou retrouver la pièce."
                folder = "vert"
            elif "livraison" in phrase and permitted(user,"document.read","rose"):
                answer = "Un bon de livraison se classe dans le sous-dossier rose. Vérifiez le lancement avant de confirmer le dépôt."
                folder = "rose"
            elif not any(permitted(user,"document.read",slug) for slug in ("jaune","rose","bleu","vert")):
                continue
            elif navigation_folder and permitted(user, "document.read", navigation_folder):
                folder = navigation_folder
        destination = ("home" if area == "priorities" else area if area in ("launches","admin") else "detail" if launch else "launches")
        return {"title":title, "answer":answer, "destination":destination,
                "launch_id":launch.id if launch and destination == "detail" else None,
                "area":area if destination == "detail" else None,
                "folder":folder if folder and permitted(user,"document.read",folder) else None,
                "requires_human_action":True,"source":navigation_source}
    return {"title":"Question à préciser", "answer":"Je n'ai pas de procédure vérifiée pour cette question ou vous n'avez pas accès à la rubrique. Reformulez votre demande ou contactez l'administrateur.",
            "destination":None,"launch_id":None,"area":None,"folder":None,
            "requires_human_action":True,"source":"FAQ intelligente · aucune recherche dans vos documents"}
