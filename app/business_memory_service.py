"""Reconnaissance déterministe et groupée des partenaires dans PostgreSQL.

Ce service ne crée aucune association et ne fusionne aucune fiche. Il classe les
correspondances et ne reconnaît automatiquement qu'un nom exact unique, un alias
confirmé unique, une référence métier exacte ou un compte Client explicitement lié.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict

from sqlalchemy import and_, case, exists, func, literal, or_, select
from sqlalchemy.orm import Session

from .access_control import can, is_admin
from .client_models import ClientAccount
from .internal_models import BusinessPartner, ExperienceNote, LaunchPartner, PartnerAlias
from .internal_service import visible_launches
from .models import Launch, User


FOLDERS = ("jaune", "rose", "bleu", "vert")
IMPORTANCE_RANK = {"critique": 0, "important": 1, "surveiller": 2, "information": 3}


def normalize_name(value: str) -> str:
    clean = unicodedata.normalize("NFKD", (value or "").casefold())
    clean = "".join(char for char in clean if not unicodedata.combining(char))
    return " ".join(re.findall(r"[\w]+", clean, flags=re.UNICODE))


def access_scope(db: Session, user: User) -> dict[str, tuple[str, ...]] | None:
    """None pour un administrateur, sinon les sous-dossiers lisibles par commande."""
    if is_admin(user):
        return None
    result = {}
    for launch in visible_launches(db, user):
        folders = tuple(slug for slug in FOLDERS if can(user, "document.read", slug, launch.id))
        if folders:
            result[launch.id] = folders
    return result


def visible_note_predicate(scope):
    if scope is None:
        return literal(True)
    clauses = [and_(ExperienceNote.launch_id == launch_id,
                    ExperienceNote.folder_slug.in_(folders))
               for launch_id, folders in scope.items()]
    return or_(*clauses) if clauses else literal(False)


def visible_partner_predicate(scope):
    if scope is None:
        return literal(True)
    launch_ids = list(scope)
    if not launch_ids:
        return literal(False)
    linked = select(LaunchPartner.partner_id).where(LaunchPartner.launch_id.in_(launch_ids))
    noted = select(ExperienceNote.partner_id).where(
        ExperienceNote.partner_id.is_not(None), visible_note_predicate(scope))
    return or_(BusinessPartner.id.in_(linked), BusinessPartner.id.in_(noted))


def _candidate_query(db: Session, user: User, query: str, party_type: str = "",
                     client_account_id: str | None = None, limit: int = 20):
    needle = normalize_name(query)
    raw = (query or "").strip().casefold()
    scope = access_scope(db, user)
    alias_score = select(func.max(func.similarity(PartnerAlias.normalized_name, needle))).where(
        PartnerAlias.partner_id == BusinessPartner.id).correlate(BusinessPartner).scalar_subquery()
    score = func.greatest(func.similarity(BusinessPartner.normalized_name, needle),
                          func.coalesce(alias_score, 0.0)).label("score")
    alias_exact = exists(select(PartnerAlias.id).where(
        PartnerAlias.partner_id == BusinessPartner.id,
        PartnerAlias.normalized_name == needle))
    alias_partial = exists(select(PartnerAlias.id).where(
        PartnerAlias.partner_id == BusinessPartner.id,
        or_(PartnerAlias.normalized_name.startswith(needle),
            PartnerAlias.normalized_name.contains(needle))))
    account_code = select(func.lower(ClientAccount.client_code)).where(
        ClientAccount.id == BusinessPartner.client_account_id).correlate(BusinessPartner).scalar_subquery()
    exact = or_(BusinessPartner.normalized_name == needle, alias_exact,
                func.lower(func.coalesce(BusinessPartner.business_reference, "")) == raw,
                account_code == raw)
    conditions = [exact]
    if len(needle) >= 2:
        conditions.extend([BusinessPartner.normalized_name.startswith(needle),
                           BusinessPartner.normalized_name.contains(needle), alias_partial])
    if len(needle) >= 4:
        conditions.append(score >= 0.36)
    statement = select(BusinessPartner, score).where(
        visible_partner_predicate(scope), or_(*conditions))
    if party_type:
        statement = statement.where(BusinessPartner.party_type == party_type)
    if client_account_id:
        # Le compte lié est prioritaire, mais le nom reste proposé si la fiche
        # n'est pas encore rattachée : la confirmation reste alors humaine.
        statement = statement.order_by(case((BusinessPartner.client_account_id == client_account_id, 0), else_=1))
    statement = statement.order_by(case((exact, 0), else_=1), score.desc(),
                                       BusinessPartner.last_activity.desc()).limit(max(1, min(limit, 50)))
    return [(partner, value) for partner, value in db.execute(statement)], scope, needle, raw


def _visible_notes(db: Session, user: User, partner_ids: list[str], scope, per_partner: int = 6):
    if not partner_ids:
        return {}, {}
    predicate = visible_note_predicate(scope)
    open_first = case((ExperienceNote.status == "open", 0), else_=1)
    importance = case({name: rank for name, rank in IMPORTANCE_RANK.items()},
                      value=ExperienceNote.importance, else_=4)
    ranked = select(
        ExperienceNote.id.label("note_id"),
        func.row_number().over(
            partition_by=ExperienceNote.partner_id,
            order_by=(open_first, importance,
                      func.coalesce(ExperienceNote.event_date, func.date(ExperienceNote.created_at)).desc(),
                      ExperienceNote.created_at.desc()),
        ).label("position"),
    ).where(ExperienceNote.partner_id.in_(partner_ids), predicate).subquery()
    notes = db.scalars(select(ExperienceNote).join(ranked, ranked.c.note_id == ExperienceNote.id)
                       .where(ranked.c.position <= per_partner)
                       .order_by(ExperienceNote.partner_id, ranked.c.position)).all()
    aggregates = db.execute(select(
        ExperienceNote.partner_id,
        func.count(ExperienceNote.id),
        func.sum(case((and_(ExperienceNote.status == "open",
                            ExperienceNote.importance.in_(("surveiller", "important", "critique"))), 1), else_=0)),
        func.sum(case((ExperienceNote.status == "open", 1), else_=0)),
        func.sum(case((ExperienceNote.status == "resolved", 1), else_=0)),
        func.sum(case((ExperienceNote.category == "retour", 1), else_=0)),
    ).where(ExperienceNote.partner_id.in_(partner_ids), predicate)
      .group_by(ExperienceNote.partner_id)).all()
    counts = {partner_id: {"total": total, "open_vigilance": vigilance or 0,
                           "open": opened or 0, "resolved": resolved or 0,
                           "positive": positive or 0}
              for partner_id, total, vigilance, opened, resolved, positive in aggregates}
    grouped = defaultdict(list)
    for note in notes:
        grouped[note.partner_id].append(note)
    return grouped, counts


def _serialize_notes(db: Session, grouped):
    notes = [note for values in grouped.values() for note in values]
    authors = {row.id: row.name for row in db.scalars(select(User).where(
        User.id.in_({note.author_id for note in notes}))).all()} if notes else {}
    launches = {row.id: row for row in db.scalars(select(Launch).where(
        Launch.id.in_({note.launch_id for note in notes if note.launch_id}))).all()} if notes else {}
    result = defaultdict(list)
    for note in notes:
        launch = launches.get(note.launch_id)
        result[note.partner_id].append({
            "id": note.id, "partner_id": note.partner_id, "launch_id": note.launch_id,
            "folder_slug": note.folder_slug, "party_type": note.party_type,
            "party_name": note.party_name, "category": note.category, "body": note.body,
            "author": authors.get(note.author_id, "Utilisateur"),
            "created_at": note.created_at.isoformat(),
            "event_date": note.event_date.isoformat() if note.event_date else None,
            "importance": note.importance, "status": note.status,
            "recommendation": note.recommendation,
            "validation_status": note.validation_status,
            "preventive_alert_enabled": note.preventive_alert_enabled,
            "evidence_version_id": note.evidence_version_id,
            "order_ref": (launch.order_ref or launch.name) if launch else None,
            "updated_at": (note.updated_at or note.created_at).isoformat(),
        })
    return result


def partner_cards(db: Session, user: User, rows, *, scope=None, needle: str = "", raw: str = "",
                  client_account_id: str | None = None):
    partners = [row[0] if isinstance(row, tuple) else row for row in rows]
    scores = {row[0].id: float(row[1] or 0) for row in rows if isinstance(row, tuple)}
    ids = [partner.id for partner in partners]
    aliases = defaultdict(list)
    for alias in db.scalars(select(PartnerAlias).where(PartnerAlias.partner_id.in_(ids))).all() if ids else []:
        aliases[alias.partner_id].append(alias)
    account_ids = [partner.client_account_id for partner in partners if partner.client_account_id]
    accounts = {row.id: row for row in db.scalars(select(ClientAccount).where(
        ClientAccount.id.in_(account_ids))).all()} if account_ids else {}
    grouped, counts = _visible_notes(db, user, ids, scope if scope is not None else access_scope(db, user))
    serialized = _serialize_notes(db, grouped)
    cards = []
    for partner in partners:
        alias_names = aliases[partner.id]
        account = accounts.get(partner.client_account_id)
        reference_values = {normalize_name(partner.business_reference or ""),
                            normalize_name(account.client_code if account else "")}
        if not needle and not client_account_id:
            match = None
        elif partner.client_account_id and client_account_id == partner.client_account_id:
            match = "client_account"
        elif needle and partner.normalized_name == needle:
            match = "exact"
        elif needle and any(alias.normalized_name == needle for alias in alias_names):
            match = "alias"
        elif needle and needle in reference_values:
            match = "reference"
        elif needle and (needle in partner.normalized_name or partner.normalized_name.startswith(needle)
                         or any(needle in alias.normalized_name for alias in alias_names)):
            match = "partial"
        else:
            match = "fuzzy"
        memory = {**counts.get(partner.id, {"total": 0, "open_vigilance": 0, "open": 0,
                                             "resolved": 0, "positive": 0}),
                  "latest": serialized.get(partner.id, [])}
        memory["recommendations"] = list(dict.fromkeys(
            note["recommendation"] for note in memory["latest"] if note.get("recommendation")))[:4]
        cards.append({
            "id": partner.id, "party_type": partner.party_type, "name": partner.name,
            "business_reference": partner.business_reference,
            "client_account_id": partner.client_account_id,
            "client_code": account.client_code if account else None,
            "aliases": [alias.name for alias in alias_names],
            "created_at": partner.created_at.isoformat(), "last_activity": partner.last_activity.isoformat(),
            "match": match, "score": round(scores.get(partner.id, 1.0 if match in {"exact", "alias", "reference", "client_account"} else 0.0), 3),
            "confirmation_required": bool(match and match not in {"exact", "alias", "reference", "client_account"}),
            "memory": memory,
        })
    return cards


def recognize(db: Session, user: User, query: str, party_type: str = "",
              client_account_id: str | None = None, limit: int = 20):
    if len(normalize_name(query)) < 2:
        return {"query": query, "status": "none", "recognized": None, "candidates": []}
    rows, scope, needle, raw = _candidate_query(db, user, query, party_type, client_account_id, limit)
    cards = partner_cards(db, user, rows, scope=scope, needle=needle, raw=raw,
                          client_account_id=client_account_id)
    automatic = [card for card in cards if not card["confirmation_required"]]
    recognized = automatic[0] if len(automatic) == 1 else None
    status = "recognized" if recognized else "confirmation_required" if cards else "none"
    return {"query": query, "normalized_query": needle, "status": status,
            "recognized": recognized, "candidates": cards}


def cards_for_partner_ids(db: Session, user: User, partner_ids: list[str]):
    scope = access_scope(db, user)
    rows = db.scalars(select(BusinessPartner).where(
        BusinessPartner.id.in_(partner_ids), visible_partner_predicate(scope))
        .order_by(BusinessPartner.name)).all() if partner_ids else []
    return partner_cards(db, user, rows, scope=scope)


def list_partner_cards(db: Session, user: User, party_type: str = "", limit: int = 200):
    scope = access_scope(db, user)
    statement = select(BusinessPartner).where(visible_partner_predicate(scope))
    if party_type:
        statement = statement.where(BusinessPartner.party_type == party_type)
    rows = db.scalars(statement.order_by(BusinessPartner.name).limit(max(1, min(limit, 200)))).all()
    return partner_cards(db, user, rows, scope=scope)


def recognize_mentions(db: Session, user: User, text: str, launch_id: str):
    normalized = normalize_name(text)
    if len(normalized) < 3:
        return []
    scope = access_scope(db, user)
    rows = db.scalars(select(BusinessPartner).where(visible_partner_predicate(scope))
                      .order_by(BusinessPartner.last_activity.desc()).limit(1000)).all()
    ids = [row.id for row in rows]
    aliases = defaultdict(list)
    for alias in db.scalars(select(PartnerAlias).where(PartnerAlias.partner_id.in_(ids))).all() if ids else []:
        aliases[alias.partner_id].append(alias.normalized_name)
    haystack = f" {normalized} "
    matches = [row for row in rows if any(f" {name} " in haystack
               for name in [row.normalized_name, *aliases[row.id]] if len(name) >= 3)]
    # Les partenaires déjà associés à la commande sont présentés en premier.
    linked = set(db.scalars(select(LaunchPartner.partner_id).where(
        LaunchPartner.launch_id == launch_id)).all())
    matches.sort(key=lambda row: (row.id not in linked, -row.last_activity.timestamp()))
    return cards_for_partner_ids(db, user, [row.id for row in matches[:10]])
