import json
from secrets import token_urlsafe

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import assistant_gemini
from app.access_models import CollaboratorProfile, LaunchAssignment
from app.client_models import ClientAccount
from app.core import SessionLocal, hash_password
from app.document_search import index_document_version, search_visible_versions
from app.email_models import OutgoingEmail
from app.internal_models import BusinessPartner, ExperienceNote
from app.main import app
from app.models import Folder, Role, User
from app.seed_operations_demo import SCENARIOS, seed
from conftest import reset_database

HEADERS = {"X-Framatex-Request": "1"}
PASSWORD = token_urlsafe(24)


@pytest.fixture(autouse=True)
def isolate_generation_budget():
    from app.assistant_routes import _limits, _lock

    with _lock:
        _limits.clear()
    yield
    with _lock:
        _limits.clear()


@pytest.fixture(scope="module")
def demo():
    reset_database()
    with SessionLocal() as db:
        admin_role = db.scalar(select(Role).where(Role.name == "Administrateur")) or Role(name="Administrateur")
        admin = User(name="Démo Assist", email="assistant-admin@test.example",
                     password_hash=hash_password(PASSWORD), roles=[admin_role])
        reader = User(name="Collaborateur rose", email="assistant-reader@test.example",
                      password_hash=hash_password(PASSWORD))
        db.add_all([admin, reader])
        db.add(ClientAccount(client_code="ASSIST-CLIENT", raison_sociale="Client fictif Assist",
                             nom_contact="Contact fictif", email="assistant-client@test.example",
                             telephone="", adresse="", pays="FR", password_hash=hash_password(PASSWORD),
                             status="active"))
        db.flush()
        launches = seed(db, admin)
        db.add(CollaboratorProfile(user_id=reader.id))
        db.add(LaunchAssignment(user_id=reader.id, launch_id=launches["B"], folder_slug="rose",
                                actions='["document.read", "controls.read"]', granted_by=admin.id))
        for folder in db.scalars(select(Folder).where(Folder.launch_id == launches["B"],
                                                     Folder.slug.in_(["rose", "vert"]))):
            doc = next(doc for doc in folder.documents if doc.deleted_at is None)
            index_document_version(db, doc.versions[-1], {
                "text_excerpt": f"identifiantrecette contenu{folder.slug} " * (15 if folder.slug == "vert" else 1)
            })
        db.commit()
    yield launches
    reset_database()


def login(client, role):
    result = client.post("/api/auth/login", headers=HEADERS, json={
        "email": f"assistant-{role}@test.example", "password": PASSWORD,
    })
    assert result.status_code == 200


def ask(client, text, launch_id=None, conversation=None):
    return client.post("/api/assistant/chat", headers=HEADERS,
                       json={"question": text, "launch_id": launch_id, "conversation": conversation})


def test_control_facts_and_verified_citations(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: True)
    sent = []

    def generate(_question, sources):
        sent.extend(sources)
        source = next(f for f in sources if "Calcul du besoin" in f["fact"])
        assert SCENARIOS["B"][0] in source["fact"]
        return assistant_gemini.GeminiAnswer(citations=[source["id"]])

    monkeypatch.setattr(assistant_gemini, "answer", generate)
    with TestClient(app) as client:
        assert ask(client, "Quel est le statut ?").status_code == 401
        login(client, "admin")
        assert client.post("/api/assistant/chat", json={"question": "bonjour"}).status_code == 403
        response = ask(client, f"Qu'est-ce qui bloque la commande {SCENARIOS['B'][0]} ?")
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["mode"] == "gemini"
        assert "Calcul du besoin" in result["answer"]
        assert result["citations"][0]["launch_id"] == demo["B"]
        assert result["citations"][0]["folder"] == "jaune"
        assert all(set(fact) == {"id", "fact", "topic"} for fact in sent)


def test_planned_controls_and_document_history_in_local_mode(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: False)
    with TestClient(app) as client:
        login(client, "admin")
        result = ask(client, "Quels contrôles sont prévus pour cette commande ?", demo["B"]).json()
        assert result["mode"] == "local"
        assert "Calcul du besoin" in result["answer"]
        assert "Commandes et avancement" not in result["answer"]
        assert any(source["folder"] == "jaune" for source in result["citations"])
        current = ask(client, "Retrouve le document Excel BE", demo["E"]).json()
        assert "Excel BE · calcul fictif · v2" in current["answer"]
        assert "Excel BE · calcul fictif · v1" not in current["answer"]
        history = ask(client, "Historique du document Excel BE", demo["E"]).json()
        assert "Excel BE · calcul fictif · v2 (courante)" in history["answer"]
        assert "Excel BE · calcul fictif · v1 (antérieure)" in history["answer"]
        assert all(source["document_id"] for source in history["citations"])


def test_scope_before_gemini_and_search_limit(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: True)
    sent = []

    def generate(_question, sources):
        sent.extend(sources)
        return assistant_gemini.GeminiAnswer(citations=[sources[-1]["id"]])

    monkeypatch.setattr(assistant_gemini, "answer", generate)
    with TestClient(app) as client:
        login(client, "reader")
        assert ask(client, "Documents ?", demo["C"]).status_code == 404
        blocked = ask(client, f"Quels documents pour la commande {SCENARIOS['C'][0]} ?")
        assert blocked.json()["mode"] == "clarification"
        assert not sent
        result = ask(client, "Retrouve le document identifiantrecette", demo["B"]).json()
        assert result["mode"] == "gemini"
        assert result["citations"][0]["folder"] == "rose"
        assert "contenurose" in str(sent) and "contenuvert" not in str(sent)
    with SessionLocal() as db:
        folder_id = db.scalar(select(Folder.id).where(Folder.launch_id == demo["B"], Folder.slug == "rose"))
        hits = search_visible_versions(db, [folder_id], ["identifiantrecette"], limit=1)
        assert len(hits) == 1 and hits[0]["folder"] == "rose"


def test_guide_fallback_and_rejected_model_citation(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: True)
    monkeypatch.setattr(assistant_gemini, "answer",
                        lambda *_: assistant_gemini.GeminiAnswer(citations=["S999"]))
    with TestClient(app) as client:
        login(client, "admin")
        guide = ask(client, "Où déposer une facture ?", demo["B"]).json()
        assert guide["mode"] == "guide" and guide["folder"] == "vert"
        result = ask(client, "Quelles validations sont en attente ?", demo["D"]).json()
        assert result["mode"] == "local" and "Fiche de prix" in result["answer"]
        assert "Réponse non vérifiée" not in result["answer"]


def test_comparison_and_followup_preserve_all_sections_and_verified_values(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: True)
    monkeypatch.setattr(assistant_gemini, "answer", lambda _, sources:
                        assistant_gemini.GeminiAnswer.model_validate(
                            {"citations": [sources[0]["id"]], "answer": "Montant inventé : 99 999 EUR"}))
    with TestClient(app) as client:
        login(client, "admin")
        question = (f"Compare les commandes {SCENARIOS['B'][0]} et {SCENARIOS['C'][0]}. "
                    "Quelles pièces manquent, quelles sont les priorités et que faire étape par étape ?")
        result = ask(client, question).json()
        assert result["mode"] == "gemini"
        assert {demo["B"], demo["C"]} <= {source["launch_id"] for source in result["citations"]}
        for text in ("Calcul du besoin", "Pièce douanière", "Priorités métier", "Étapes à suivre"):
            assert text in result["answer"]
        assert "99 999" not in result["answer"]
        table = next(section for section in result["sections"] if section["comparison"])
        assert {item["order"]["reference"] for item in table["items"]} == {SCENARIOS["B"][0], SCENARIOS["C"][0]}
        assert all(item["order"]["status"] == "En cours" and item["order"]["fields"]["Quantité"] == "1800"
                   for item in table["items"])
        missing = [item for section in result["sections"] for item in section["items"] if item.get("status") == "missing"]
        assert {"Calcul du besoin", "Pièce douanière"} <= {item["heading"] for item in missing}
        assert {item["source_id"] for item in missing} <= {source["id"] for source in result["citations"]}
        assert any(section["ordered"] for section in result["sections"])
        follow_up = ask(client, "Et les validations ?", conversation=result["conversation"]).json()
        assert {demo["B"], demo["C"]} == {source["launch_id"] for source in follow_up["citations"]}
        second = ask(client, "Et les pièces manquantes de la seconde ?", launch_id=demo["B"],
                     conversation=result["conversation"]).json()
        assert {demo["C"]} == {source["launch_id"] for source in second["citations"]}
        assert "Pièce douanière" in second["answer"] and "Calcul du besoin" not in second["answer"]
        multi = ask(client, "Quelles pièces manquent, quels documents sont présents ?", demo["B"]).json()
        assert {"Documents et versions", "Pièces manquantes et validations"} <= {
            section["title"] for section in multi["sections"]}


def test_conversation_is_bound_to_session_and_rechecks_access(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: False)
    with TestClient(app) as admin, TestClient(app) as reader, TestClient(app) as other_admin:
        login(admin, "admin")
        login(other_admin, "admin")
        login(reader, "reader")
        memory = ask(admin, "Quels sont les documents ?", demo["C"]).json()["conversation"]
        for client in (reader, other_admin):
            result = ask(client, "Et les validations ?", conversation=memory).json()
            assert result["mode"] == "clarification"
            assert not result["citations"] and SCENARIOS["C"][0] not in result["answer"]
        comparison = ask(reader, f"Compare {SCENARIOS['B'][0]} et {SCENARIOS['C'][0]}").json()
        assert comparison["mode"] == "clarification" and not comparison["citations"]
        follow = ask(reader, "Livre les contrôles de la commande", demo["B"]).json()["conversation"]
        with SessionLocal() as db:
            grant = db.scalar(select(LaunchAssignment).where(LaunchAssignment.launch_id == demo["B"]))
            grant.actions = "[]"
            db.commit()
        try:
            revoked = ask(reader, "Et les pièces manquantes ?", conversation=follow).json()
            assert revoked["mode"] == "clarification" and not revoked["citations"]
        finally:
            with SessionLocal() as db:
                grant = db.scalar(select(LaunchAssignment).where(LaunchAssignment.launch_id == demo["B"]))
                grant.actions = '["document.read", "controls.read"]'
                db.commit()


def test_local_procedure_and_priorities_when_gemini_fails(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: True)

    def unavailable(*_):
        raise assistant_gemini.GeminiUnavailable()

    monkeypatch.setattr(assistant_gemini, "answer", unavailable)
    with TestClient(app) as client:
        login(client, "admin")
        result = ask(client, "Quelles pièces manquent et comment déposer une facture ?", demo["B"]).json()
        assert result["mode"] == "local"
        assert "Calcul du besoin" in result["answer"] and "Guide local" in result["answer"]
        assert any(source["folder"] == "vert" for source in result["citations"])
        result = ask(client, "Quelles sont les anomalies et les priorités ?", demo["E"]).json()
        assert "Anomalies à examiner" in result["answer"] and "Priorités métier" in result["answer"]
        assert any(source["area"] == "quality" for source in result["citations"])


def test_client_session_cannot_use_internal_assistant(demo):
    with TestClient(app) as client:
        login_result = client.post("/api/client/login", headers=HEADERS, json={
            "email": "assistant-client@test.example", "password": PASSWORD,
        })
        assert login_result.status_code == 200
        assert client.get("/api/client/me").status_code == 200
        assert ask(client, "Quels sont les documents ?", demo["B"]).status_code == 401
        assert client.post("/api/assistant/guide", headers=HEADERS,
                           json={"question": "Où déposer une facture ?"}).status_code == 401


def test_gemini_sdk_request_and_structured_response(monkeypatch):
    sdk_client = assistant_gemini.genai.Client
    received = []

    def respond(request):
        received.append(request)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{
            "text": json.dumps({"citations": ["S1"]}),
        }]}}]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as http_client:
        def client(**kwargs):
            kwargs["http_options"].httpx_client = http_client
            return sdk_client(**kwargs)

        monkeypatch.setattr(assistant_gemini.genai, "Client", client)
        monkeypatch.setenv("GEMINI_API_KEY", token_urlsafe(24))
        monkeypatch.delenv("FRAMATEX_GEMINI_MODEL", raising=False)
        result = assistant_gemini.answer("Que manque-t-il ?", [{"id": "S1", "fact": "Une pièce manque."}])

    assert result.citations == ["S1"]
    assert len(received) == 1
    assert assistant_gemini.DEFAULT_MODEL + ":generateContent" in received[0].url.path
    payload = json.loads(received[0].content)
    assert payload["generationConfig"]["responseMimeType"] == "application/json"
    assert json.loads(payload["contents"][0]["parts"][0]["text"])["sources"][0]["id"] == "S1"


def test_memory_answers_and_source_permissions(demo, monkeypatch):
    def forbidden(*args):
        pytest.fail("Memory notes must stay on the Framatex server")

    monkeypatch.setattr(assistant_gemini, "enabled", lambda: True)
    monkeypatch.setattr(assistant_gemini, "answer", forbidden)
    with SessionLocal() as db:
        author = db.scalar(select(User).where(User.email == "assistant-admin@test.example"))
        partner = BusinessPartner(name="Fibres Recette", normalized_name="fibres recette", party_type="fournisseur")
        db.add(partner)
        db.flush()
        for folder, body in (("rose", "Écart public pour le lecteur rose."), ("vert", "Détail réservé au dossier vert.")):
            db.add(ExperienceNote(launch_id=demo["B"], folder_slug=folder, partner_id=partner.id,
                                  party_type="fournisseur", party_name=partner.name, category="qualite",
                                  body=body, recommendation="Contrôler le lot reçu.", author_id=author.id))
        db.commit()
    with TestClient(app) as client:
        login(client, "reader")
        result = ask(client, "Quels incidents de qualité avons-nous eus avec le fournisseur Fibres Recette ?").json()
        assert result["mode"] == "local"
        assert "Écart public" in result["answer"] and "Détail réservé" not in result["answer"]
        assert "Contrôler le lot reçu" in result["answer"]
        assert len(result["citations"]) == 1
        note_id = result["citations"][0]["note_id"]
        assert client.get(f"/api/workspace/business-memory/{note_id}").status_code == 200
        answer = ask(client, "Quelles recommandations appliquer avec ce fournisseur ?", demo["B"]).json()
        assert "Contrôler le lot reçu" in answer["answer"]


def test_separate_guide_and_business_chat(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: False)
    with TestClient(app) as client:
        login(client, "admin")
        guide = client.post("/api/assistant/guide", headers=HEADERS,
                            json={"question": "Comment consulter la mémoire métier ?"}).json()
        assert guide["destination"] == "experience"
        assert "sections" not in guide
        chatbot = "/api/assistant/chat?business_only=true"
        procedure = client.post(chatbot, headers=HEADERS,
                                json={"question": "Où déposer une facture ?"}).json()
        assert procedure["mode"] == "business_help" and procedure["destination"] == "assistant"
        result = client.post(chatbot, headers=HEADERS, json={
            "question": "Quelles pièces manquent et comment déposer une facture ?",
            "launch_id": demo["B"],
        }).json()
        assert "Calcul du besoin" in result["answer"]
        assert "Guide local" not in result["answer"]


def test_free_form_navigation_uses_only_verified_destination(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: True)
    monkeypatch.setattr(assistant_gemini, "navigate", lambda question: assistant_gemini.NavigationIntent(
        area="documents", folder="rose", explanation="Recherche d'une pièce"))
    with TestClient(app) as client:
        login(client, "admin")
        response = client.post("/api/assistant/guide", headers=HEADERS,
                               json={"question": "Je ne sais plus où retrouver le justificatif logistique"})
        assert response.status_code == 200
        assert response.json()["destination"] == "launches"
        assert response.json()["folder"] == "rose"
        assert "Gemini" in response.json()["source"]


def test_followup_filters_previous_order_list(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: False)
    with TestClient(app) as client:
        login(client, "admin")
        listing = ask(client, "Liste les commandes consultables").json()
        assert listing["citations"]
        result = ask(client, "lesquelles sont en attentes", conversation=listing["conversation"]).json()
        assert result["mode"] == "local"
        assert result["sections"][0]["title"] == "Commandes par statut"
        assert f"sur {len(listing['citations'])} commandes" in result["answer"]
        assert {source["launch_id"] for source in result["citations"]} <= {
            source["launch_id"] for source in listing["citations"]
        }


def test_business_chat_interprets_before_searching_partner_directory(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: True)
    questions = []

    def interpret(question, **context):
        questions.append((question, context))
        return assistant_gemini.QuestionIntent(action="partner_list", party_type="fournisseur")

    monkeypatch.setattr(assistant_gemini, "interpret", interpret)
    with TestClient(app) as client:
        login(client, "admin")
        response = client.post("/api/assistant/chat?business_only=true", headers=HEADERS,
                               json={"question": "Avec qui on se fournit déjà ?"})
        assert response.status_code == 200
        result = response.json()
        assert questions[0][0] == "Avec qui on se fournit déjà ?"
        assert result["interpretation"] == "gemini"
        assert result["sections"][0]["title"] == "Partenaires"


def test_select_second_order_from_displayed_list(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: False)
    with TestClient(app) as client:
        login(client, "admin")
        listing = ask(client, "Liste les commandes consultables").json()
        selected = ask(client, "Quel est le statut de la deuxième ?", conversation=listing["conversation"]).json()
        assert selected["context_launch_id"] == listing["citations"][1]["launch_id"]
        assert {item["launch_id"] for item in selected["citations"]} == {selected["context_launch_id"]}


def test_document_chat_indexes_published_versions_and_respects_permissions(demo, monkeypatch):
    import pymupdf
    from sqlalchemy import text
    from app.document_index_models import DocumentIndexJob, DocumentPassage
    from app.document_index_worker import claim, process

    monkeypatch.setattr(assistant_gemini, "enabled", lambda: False)
    monkeypatch.delenv("FRAMATEX_DOCUMENT_EMBEDDINGS_URL", raising=False)

    def pdf_upload(word):
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((60, 70), "Page de couverture du rapport logistique.")
            pdf.new_page().insert_text((60, 70), f"Compte rendu du controle de fabrication {word}.")
            return "rapport.pdf", pdf.tobytes(), "application/pdf"

    def ask_business(client, word):
        response = client.post("/api/assistant/chat?business_only=true", headers=HEADERS,
                               json={"question": f"Retrouve le document {word}", "launch_id": demo["B"]})
        assert response.status_code == 200, response.text
        return response.json()

    with TestClient(app) as client:
        login(client, "admin")
        def upload(folder, word):
            response = client.post(f"/api/launches/{demo['B']}/documents", headers=HEADERS,
                                   data={"folder": folder, "title": "Rapport logistique", "doc_type": "Autre"},
                                   files={"file": pdf_upload(word)})
            assert response.status_code == 201, response.text
            return response.json()

        rose = upload("rose", "Quarzancien")
        hidden = upload("vert", "Quarzsecret")
        response = client.post(f"/api/documents/{rose['id']}/versions", headers=HEADERS,
                               files={"file": pdf_upload("Quarzactuel")})
        assert response.status_code == 201, response.text
        latest = response.json()["latest"]["id"]
        assert not ask_business(client, "Quarzactuel")["citations"]
        while job := claim():
            process(job, "tesseract", None)
        with SessionLocal() as db:
            assert db.get(DocumentIndexJob, latest).status == "indexed"

        login(client, "reader")
        result = ask_business(client, "Quarzactuel")
        assert len(result["citations"]) == 1 and "Quarzactuel" in result["answer"]
        assert result["citations"][0]["version_id"] == latest
        assert result["citations"][0]["location"] == {"page": 2, "method": "pdf_text"}
        assert not ask_business(client, "Quarzancien")["citations"]
        assert not ask_business(client, "Quarzsecret")["citations"]
        previous = ask_business(client, "historique Quarzancien")
        assert previous["citations"][0]["version_id"] == rose["latest"]["id"]
        response = client.get(f"/api/document-versions/{latest}/intake")
        assert response.status_code == 200
        assert response.json()["indexing_status"] == "indexed"

    with SessionLocal.begin() as db:
        available = db.scalar(text("SELECT EXISTS (SELECT FROM pg_available_extensions WHERE name = 'vector')"))
        if available:
            db.execute(text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public"))
            for version in (latest, rose["latest"]["id"], hidden["latest"]["id"]):
                db.add(DocumentPassage(version_id=version, position=50, content="Emballage et conditionnement",
                                        location={"page": 2}, embedding=[0.6, 0.8], embedding_model="test"))
            db.flush()
            visible_folder = db.scalar(select(Folder.id).where(Folder.launch_id == demo["B"], Folder.slug == "rose"))
            results = search_visible_versions(db, [visible_folder], ["packaging"], semantic=("test", [0.6, 0.8]))
            assert [(row["version_id"], row["excerpt"]) for row in results] == [(latest, "Emballage et conditionnement")]


def test_email_history_is_admin_only_and_states_smtp_limit(demo, monkeypatch):
    monkeypatch.setattr(assistant_gemini, "enabled", lambda: False)
    subject = "Confirmation fictive Assist"
    with SessionLocal() as db:
        db.add(OutgoingEmail(idempotency_key="assistant-email-history", status="accepted_smtp",
            origin="automation", mode="simulation", from_address="noreply@example.test",
            to_json='["client@example.test"]', subject=subject, text_body="Corps fictif",
            html_body="<p>Corps fictif</p>", launch_id=demo["B"]))
        db.commit()
    with TestClient(app) as admin, TestClient(app) as reader:
        login(admin, "admin")
        result = ask(admin, "Quels emails ont été envoyés pour cette commande ?", demo["B"]).json()
        assert subject in result["answer"]
        assert "réception non prouvée" in result["answer"]
        assert result["citations"][0]["destination"] == "messaging"
        login(reader, "reader")
        restricted = ask(reader, "Quels emails ont été envoyés pour cette commande ?", demo["B"]).json()
        assert subject not in restricted["answer"] and not restricted["citations"]


@pytest.mark.parametrize("failure", ["network", "quota", "invalid_plan", "list_instead_of_count"])
def test_business_order_count_clarifies_without_matching_gemini_plan(demo, monkeypatch, failure):
    sdk_client = assistant_gemini.genai.Client
    calls = []

    def respond(request):
        calls.append(request.url.path)
        if failure == "network":
            raise httpx.ConnectError("Simulation de panne", request=request)
        if failure == "quota":
            return httpx.Response(429, json={"error": {
                "code": 429, "message": "Simulation de quota", "status": "RESOURCE_EXHAUSTED",
            }})
        plan = {"operation": "list"}
        if failure == "invalid_plan":
            plan.update(operation="count", date_from="2026-11-01")
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{
            "text": json.dumps({"action": "order_query", "order_query": plan}),
        }]}}]})

    monkeypatch.setenv("FRAMATEX_ASSIST_GEMINI_ENABLED", "1")
    monkeypatch.setenv("FRAMATEX_BUSINESS_GEMINI_RANKING", "0")
    monkeypatch.setenv("GEMINI_API_KEY", token_urlsafe(24))
    with httpx.Client(transport=httpx.MockTransport(respond)) as http_client:
        def client_factory(**kwargs):
            kwargs["http_options"].httpx_client = http_client
            return sdk_client(**kwargs)

        monkeypatch.setattr(assistant_gemini.genai, "Client", client_factory)
        with TestClient(app) as client:
            login(client, "admin")
            response = client.post("/api/assistant/chat?business_only=true", headers=HEADERS, json={
                "question": "Combien de commandes en validation hors client Atlas depuis lundi ?",
            })
            assert response.status_code == 200
            result = response.json()
            assert result["mode"] == "clarification"
            assert result["interpretation"] == ("gemini" if failure == "list_instead_of_count" else "local")
            assert result["citations"] == []
    assert len(calls) == 1
