"""Deterministic tests of the structured business-query executor."""
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.business_chat_queries import OrderQuery, matches, business_date, execute_order_query
from app.assistant_service import Conversation
from app.assistant_gemini import QuestionIntent


def row(**kwargs):
    values = dict(id="1", status="En cours", client_name="Établissements Atlas", order_ref="FR-001",
                  orli_ref=None, name="Tissu", created_at=datetime(2026, 11, 1, tzinfo=timezone.utc),
                  updated_at=datetime(2026, 11, 20, tzinfo=timezone.utc))
    return SimpleNamespace(**(values | kwargs))


def op(**kwargs):
    return SimpleNamespace(**(dict(workshop="Atelier Nord", desired_date=date(2026, 11, 25)) | kwargs))


@pytest.mark.parametrize("query,expected", [
    ({"client": "etablissements atlas", "statuses": ["en cours"]}, True),
    ({"client": "atlas", "exclude_statuses": ["en cours"]}, False),
    ({"client": "inconnu"}, False),
    ({"workshop": "nord", "reference": "fr-001"}, True),
    ({"date_field": "created", "date_from": "2026-11-01", "date_to": "2026-11-01"}, True),
    ({"date_field": "updated", "date_to": "2026-11-19"}, False),
    ({"overdue": True}, True),
])
def test_combined_filters(query, expected):
    assert matches(row(), op(), OrderQuery(**query), date(2026, 11, 29)) is expected


def test_deadline_boundary_and_unknown():
    query = OrderQuery(overdue=True)
    assert not matches(row(), None, query, date(2026, 11, 29))
    assert not matches(row(), op(desired_date=date(2026, 11, 29)), query, date(2026, 11, 29))
    assert not matches(row(status="Clôturée"), op(), query, date(2026, 11, 29))


@pytest.mark.parametrize("query", [
    {"date_field": "created"},
    {"date_from": "2026-11-01"},
    {"date_field": "created", "date_from": "2026-11-30", "date_to": "2026-11-01"},
    {"statuses": ["en cours"], "exclude_statuses": ["en cours"]},
    {"sql": "select * from users"},
])
def test_invalid_plan(query):
    with pytest.raises(ValidationError):
        OrderQuery(**query)


def test_intent_requires_plan():
    with pytest.raises(ValidationError):
        QuestionIntent(action="order_query")


def test_scope_and_count(monkeypatch):
    from app import business_chat_queries as module
    from app.assistant_service import Fact

    rows = [row(id=str(i)) for i in range(1, 9)]
    monkeypatch.setattr(module, "visible_launches", lambda db, user: rows)
    monkeypatch.setattr(module, "order_fact", lambda db, r, **kw: Fact(r.id, r.name, r.id))
    class DB:
        def scalars(self, stmt):
            return []
    result = execute_order_query(DB(), None, OrderQuery(operation="count", client="Atlas"), None, Conversation())
    assert "8 sur 8" in result.sections[0].note
    assert len(result.sections[0].facts) == 5
    assert result.context.listed_launches == ("1", "2", "3", "4", "5")
    result = execute_order_query(DB(), None, OrderQuery(scope="previous_list"), None,
                                 Conversation(listed_launches=("2", "unreadable")))
    assert [f.launch_id for f in result.sections[0].facts] == ["2"]
    assert execute_order_query(DB(), None, OrderQuery(scope="current"), "unreadable", Conversation()).clarification
    assert execute_order_query(DB(), None, OrderQuery(scope="previous_list"), None, Conversation()).clarification
