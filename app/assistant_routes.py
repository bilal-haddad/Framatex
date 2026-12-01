"""Authenticated, source-backed Framatex Assist conversation endpoint."""
from __future__ import annotations

import os
import re

from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from hmac import digest
from threading import Lock
from time import monotonic

import jwt
from fastapi import APIRouter, Depends, Request
from pydantic import ConfigDict, Field
from sqlalchemy.orm import Session

from . import assistant_gemini, document_embeddings
from .business_chat_queries import execute_order_query
from .assistant_service import (
    Conversation, Retrieval, _ALL, _COLLECTIVE_PROBLEMS, _COMPARE, document_terms, fold, partner_directory, retrieve,
)
from .core import COOKIE, SECRET_KEY, get_current_user, get_db
from .models import User
from .workspace_routes import GuideRequest, guide

router = APIRouter()
_limits = OrderedDict()
_lock = Lock()
_ORDER_COUNT = re.compile(r"\b(?:combien\s+(?:de|d')|nombre\s+(?:de|d')|compte[rz]?\s+(?:les|mes|nos))\s*(?:commandes|lancements)\b")
_context_key = digest(SECRET_KEY.encode(), b"framatex-assistant-context", "sha256")


class ChatRequest(GuideRequest):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=2, max_length=1000)
    conversation: str | None = Field(default=None, max_length=2048)


def read_context(token: str | None, user_id: str, session_id: str) -> Conversation:
    if token:
        try:
            claims = jwt.decode(token, _context_key, algorithms=["HS256"], audience="framatex-assist")
            if claims.get("user") == user_id and claims.get("session") == session_id:
                return Conversation(tuple(claims["launches"]), tuple(claims["topics"]), tuple(claims["terms"]),
                                    tuple(claims.get("listed_launches", ())))
        except (jwt.InvalidTokenError, KeyError, TypeError):
            pass
    return Conversation()


def write_context(context: Conversation, user_id: str, session_id: str) -> str:
    return jwt.encode({"aud": "framatex-assist", "user": user_id, "session": session_id,
                       "launches": context.launches, "topics": context.topics, "terms": context.terms,
                       "listed_launches": context.listed_launches,
                       "exp": datetime.now(timezone.utc) + timedelta(minutes=30)}, _context_key, algorithm="HS256")


def allow_generation(user_id: str) -> bool:
    now = monotonic()
    with _lock:
        while _limits and next(iter(_limits.values()))[0] <= now - 60:
            _limits.popitem(last=False)
        start, count = _limits.get(user_id, (now, 0))
        if count >= 8 or (user_id not in _limits and len(_limits) >= 4096):
            return False
        _limits[user_id] = (start, count + 1)
        return True


@router.post("/api/assistant/chat")
def chat(payload: ChatRequest, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db), business_only: bool = False):
    from .main import must

    must(user, "launch.read")
    user_id = user.id
    session_id = jwt.decode(request.cookies[COOKIE], SECRET_KEY, algorithms=["HS256"])["jti"]
    context = read_context(payload.conversation, user_id, session_id)
    launch_id = payload.launch_id
    if not launch_id and len(context.launches) == 1:
        launch_id = context.launches[0]
    question = payload.question
    intent = None
    interpreted = False
    if business_only and assistant_gemini.enabled() and allow_generation(user_id):
        # Do not hold a database connection during the remote request.
        db.commit()
        try:
            intent = assistant_gemini.interpret(question, has_order_list=bool(context.listed_launches),
                                                has_launch_context=bool(launch_id or context.launches))
            interpreted = True
        except assistant_gemini.GeminiUnavailable:
            pass
    directory = re.search(r"\b(?:list\w*|affich\w*|montr\w*)\b\s*(?:[- ]?moi\s+)?(?:(?:les|des|nos|mes)\s+)?\b(partenaires?|fournisseurs?|ateliers?|clients?)\b",
                          fold(question)) if business_only else None
    collective_history = _COLLECTIVE_PROBLEMS.search(fold(question))
    order_plan = intent.order_query if intent and intent.action == "order_query" else None
    if business_only and _ORDER_COUNT.search(fold(question)) and (
        not order_plan or order_plan.operation != "count" or collective_history
    ):
        result = Retrieval([], context, "Je n’ai pas pu valider le périmètre du comptage. "
                           "Précisez les commandes à compter et les critères à appliquer.")
    elif order_plan and not collective_history:
        result = execute_order_query(db, user, order_plan, payload.launch_id, context)
    elif not collective_history and (directory or (intent and intent.action == "partner_list")):
        party = directory[1].rstrip("s") if directory else (intent.party_type or "")
        result = partner_directory(db, user, "" if party == "partenaire" else party, context)
    else:
        if not collective_history and intent and intent.action == "business_question" and intent.question and len(intent.question.strip()) >= 2:
            question = intent.question.strip()
        semantic = None
        service = document_embeddings.configured() if business_only else None
        if service and (terms := document_terms([fold(question)], set())):
            db.commit()
            try:
                semantic = (service.model, service.embed([" ".join(terms)])[0])
            except document_embeddings.EmbeddingUnavailable:
                pass
        result = retrieve(db, user, question, payload.launch_id, context, include_procedures=not business_only,
                          semantic=semantic)
        if question != payload.question and (not result.sections or result.clarification):
            result = retrieve(db, user, payload.question, payload.launch_id, context,
                              include_procedures=not business_only)
    token = write_context(result.context, user_id, session_id)
    if not result.sections:
        if result.clarification:
            return {"title": "Framatex Assist", "answer": result.clarification, "mode": "clarification",
                    "citations": [], "context_launch_id": None, "conversation": token,
                    "interpretation": "gemini" if interpreted else "local"}
        if business_only:
            return {"title": "Chatbot métier",
                    "answer": "Posez une question sur une commande, ses documents ou la mémoire métier. Pour une procédure, ouvrez l’assistant de prise en main.",
                    "mode": "business_help", "destination": "assistant", "citations": [], "conversation": token}
        return {**guide(GuideRequest(question=payload.question[:500], launch_id=launch_id), user, db),
                "mode": "guide", "citations": [], "conversation": token}
    if len(result.sections) == 1 and result.sections[0].title == "Guide local":
        fact = result.sections[0].facts[0]
        return {"title": fact.label, "answer": fact.text, "mode": "guide", "source": "Guide de navigation intégré",
                "destination": fact.destination, "launch_id": fact.launch_id, "area": fact.area, "folder": fact.folder,
                "requires_human_action": True, "citations": [], "conversation": token}

    indexed = {}
    grouped = []
    candidates = []
    for section in result.sections:
        identifiers = []
        for fact in section.facts:
            identifier = f"S{len(indexed) + 1}"
            indexed[identifier] = fact
            identifiers.append(identifier)
            if not section.ordered and section.title not in {"Priorités métier", "Guide local"} and len(candidates) < 40:
                candidates.append({"id": identifier, "fact": fact.text, "topic": section.title})
        grouped.append((section, identifiers))

    rank = {}
    source = "Données Framatex"
    mode = "local"
    complex_question = _ALL.search(fold(payload.question)) or _COMPARE.search(fold(payload.question))
    rank_with_gemini = not business_only or (interpreted and complex_question
                                             and os.getenv("FRAMATEX_BUSINESS_GEMINI_RANKING") == "1")
    if candidates and rank_with_gemini and assistant_gemini.enabled() and allow_generation(user_id):
        db.close()
        try:
            response = assistant_gemini.answer(payload.question, candidates)
            allowed = {item["id"] for item in candidates}
            if response.citations and all(identifier in allowed for identifier in response.citations):
                rank = {identifier: i for i, identifier in enumerate(dict.fromkeys(response.citations))}
                source, mode = "Gemini · Sources Framatex vérifiées", "gemini"
        except assistant_gemini.GeminiUnavailable:
            source = "Données Framatex · Gemini indisponible"

    sections = []
    citations = []
    for section, identifiers in grouped:
        if not section.ordered and section.title not in {"Priorités métier", "Guide local"}:
            identifiers.sort(key=lambda item: rank.get(item, len(rank)))
        items = []
        for identifier in identifiers:
            fact = indexed[identifier]
            item = {"text": fact.text, "source_id": identifier}
            if section.comparison:
                item["order"] = fact.order
            if not section.ordered and fact.status:
                item.update(heading=fact.heading, status=fact.status, detail=fact.detail)
            items.append(item)
        sections.append({"title": section.title, "items": items, "ordered": section.ordered,
                         "note": section.note, "comparison": section.comparison})
        citations.extend(indexed[item].citation(item) for item in identifiers)
    answer = "\n\n".join("\n".join([section["title"], *(item["text"] for item in section["items"]),
                                   *([section["note"]] if section["note"] else [])]) for section in sections)
    return {"title": "Chatbot métier" if business_only else "Framatex Assist", "answer": answer, "sections": sections, "source": source, "mode": mode,
            "conversation": token, "interpretation": "gemini" if interpreted else "local",
            "context_launch_id": result.context.launches[0] if len(result.context.launches) == 1 else None,
            "citations": citations}
