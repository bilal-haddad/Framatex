"""Validated, read-only order queries for the business chatbot."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from .assistant_service import Conversation, Retrieval, Section, fold, order_fact
from .internal_models import LaunchOperations
from .internal_service import visible_launches

BUSINESS_TZ = ZoneInfo("Africa/Casablanca")
Status = Literal["a completer", "en attente", "en cours", "en validation", "cloture"]


class OrderQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    scope: Literal["all", "current", "previous_list"] = "all"
    operation: Literal["list", "count"] = "list"
    statuses: list[Status] = Field(default_factory=list, max_length=5)
    exclude_statuses: list[Status] = Field(default_factory=list, max_length=5)
    client: str | None = Field(default=None, min_length=1, max_length=150)
    reference: str | None = Field(default=None, min_length=1, max_length=100)
    workshop: str | None = Field(default=None, min_length=1, max_length=150)
    date_field: Literal["created", "updated", "desired"] | None = None
    date_from: date | None = None
    date_to: date | None = None
    overdue: bool = False

    @model_validator(mode="after")
    def check_filters(self):
        if bool(self.date_field) != bool(self.date_from or self.date_to):
            raise ValueError("date field and at least one bound are required together")
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("inverted date range")
        if set(self.statuses) & set(self.exclude_statuses):
            raise ValueError("contradictory status filters")
        return self


def today():
    return datetime.now(BUSINESS_TZ).date()


def status_key(value):
    key = fold(value or "").strip()
    return "cloture" if key in {"cloture", "cloturee", "clotures", "cloturees"} else key


def business_date(value):
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(BUSINESS_TZ).date()
    return value


def contains(value, term):
    return bool(value and fold(term) in fold(value))


def matches(row, operations, query, current_date):
    status = status_key(row.status)
    if query.statuses and status not in query.statuses:
        return False
    if status in query.exclude_statuses:
        return False
    if query.client and not contains(row.client_name, query.client):
        return False
    if query.reference and not any(contains(v, query.reference) for v in
                                   (row.order_ref, row.orli_ref, row.name)):
        return False
    if query.workshop and not contains(operations.workshop if operations else None, query.workshop):
        return False
    desired = operations.desired_date if operations else None
    if query.overdue and (not desired or desired >= current_date or status == "cloture"):
        return False
    if query.date_field:
        value = {"created": row.created_at, "updated": row.updated_at, "desired": desired}[query.date_field]
        value = business_date(value)
        if value is None or (query.date_from and value < query.date_from) or (query.date_to and value > query.date_to):
            return False
    return True


def execute_order_query(db, user, query: OrderQuery, launch_id: str | None, context: Conversation):
    rows = visible_launches(db, user)
    if query.scope == "current":
        ids = [launch_id] if launch_id else list(context.launches)
        if not ids:
            return Retrieval([], context, "Quelle commande souhaitez-vous examiner ?")
        if not set(ids) <= {r.id for r in rows}:
            return Retrieval([], Conversation(), "La commande demandée n’est pas consultable.")
        rows = [r for r in rows if r.id in ids]
    elif query.scope == "previous_list":
        if not context.listed_launches:
            return Retrieval([], context, "Je n’ai pas de liste précédente à filtrer. Demandez d’abord une liste de commandes.")
        rows = [r for r in rows if r.id in context.listed_launches]

    current_date = today()
    # Batch reads, including only authorized launch IDs; no generated SQL.
    operations = {}
    ids = [r.id for r in rows]
    for start in range(0, len(ids), 400):
        for op in db.scalars(select(LaunchOperations).where(LaunchOperations.launch_id.in_(ids[start:start + 400]))):
            operations[op.launch_id] = op
    matching = [r for r in rows if matches(r, operations.get(r.id), query, current_date)]
    shown = matching[:5]
    criteria = []
    if query.statuses:
        criteria.append("statuts : " + ", ".join(query.statuses))
    if query.exclude_statuses:
        criteria.append("hors statuts : " + ", ".join(query.exclude_statuses))
    for label, value in (("client", query.client), ("référence", query.reference), ("atelier", query.workshop)):
        if value:
            criteria.append(f"{label} contient « {value} »")
    if query.date_field:
        field = {"created": "création", "updated": "mise à jour", "desired": "date souhaitée"}[query.date_field]
        criteria.append(f"{field} : {query.date_from or 'sans début'} à {query.date_to or 'sans fin'} (bornes incluses)")
    if query.overdue:
        criteria.append(f"date souhaitée avant le {current_date}, commande non clôturée (pas une preuve de non-livraison)")
    note = f"{len(matching)} sur {len(rows)} commandes consultables correspondent."
    if query.scope == "previous_list":
        note += " Périmètre : les commandes affichées dans la liste précédente et encore accessibles."
    if criteria:
        note += " Critères : " + " ; ".join(criteria) + "."
    if len(matching) > len(shown):
        note += " Les cinq premières correspondances seulement sont affichées."
    if query.overdue:
        missing = sum(not operations.get(r.id) or not operations[r.id].desired_date for r in rows)
        note += f" {missing} commandes du périmètre sans date souhaitée (non classées par échéance)."
    facts = [order_fact(db, r, include_operations=True) for r in shown]
    # Context stores displayed rows, never an undisclosed truncated result set.
    new_context = replace(context, launches=tuple(r.id for r in shown) if len(shown) == 1 else (),
                          topics=("overview",), terms=(), listed_launches=tuple(r.id for r in shown))
    return Retrieval([Section("Nombre de commandes" if query.operation == "count" else "Commandes correspondant aux critères",
                              facts, ordered=True, note=note)], new_context)
