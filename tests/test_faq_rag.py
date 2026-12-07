"""Regression corpus for the local FAQ retrieval layer."""
from app.faq_knowledge import FAQ_ENTRIES, complexity, response, search


FAQ_CASES = (
    ("nouveau dossier de fabrication", "orders-create"),
    ("comment creer un lancement", "orders-create"),
    ("je dois créer commande", "orders-create"),
    ("modifier les champs de la commande", "orders-edit"),
    ("corriger un dossier", "orders-edit"),
    ("ou voir le statut", "orders-status"),
    ("état du lancement", "orders-status"),
    ("les sous dossiers couleurs", "folders-four"),
    ("pourquoi bleu absent", "folders-restricted"),
    ("mon dossier est inaccessible", "folders-restricted"),
    ("je veux déposer un document", "documents-upload"),
    ("ajouter un fichier", "documents-upload"),
    ("où mettre une facture", "documents-invoice"),
    ("factur", "documents-invoice"),
    ("bon de livraison", "documents-delivery"),
    ("bon de livrason", "documents-delivery"),
    ("rechercher une pièce", "documents-search"),
    ("retrouver un fichier", "documents-search"),
    ("version suivante", "documents-version"),
    ("nouvelle version document", "documents-version"),
    ("supprimer une pièce", "documents-delete"),
    ("mettre document corbeille", "documents-delete"),
    ("complétude documentaire", "validation-checklist"),
    ("pièces manquantes", "validation-checklist"),
    ("checklist", "validation-checklist"),
    ("valider document", "validation-document"),
    ("approbation pièce", "validation-document"),
    ("voir alertes", "alerts"),
    ("incohérence", "alerts"),
    ("changer les droits collaborateur", "access-matrix"),
    ("matrice accès", "access-matrix"),
    ("scanner le passeport QR", "access-qr"),
    ("qr est une autorisation", "access-qr"),
    ("même qr après modification", "qr-refresh"),
    ("actualiser le passeport", "qr-refresh"),
    ("historique emails dossier", "mail-history"),
    ("communications de commande", "mail-history"),
    ("rédiger brouillon", "mail-draft"),
    ("nouveau message email", "mail-draft"),
    ("OCR incorrect", "ocr"),
    ("extraction mal lue", "ocr"),
    ("retour expérience client", "memory"),
    ("historique fournisseur", "memory"),
    ("différence entre FAQ et chatbot", "chatbot-separate"),
    ("chatbot ou faq", "chatbot-separate"),
    ("sans Gemini", "local-fallback"),
    ("FAQ sans IA", "local-fallback"),
    ("comment fonctionne le passeport QR", "access-qr"),
    ("comment récupérer mon mot de passe administrateur", None),
    ("quel est le prix du tissu", None),
)


def test_fifty_faq_questions_are_retrieved_or_safely_refused():
    assert len(FAQ_CASES) >= 50
    for question, expected in FAQ_CASES:
        ranked = search(question)
        if expected is None:
            assert not ranked or ranked[0][0] < 0.50, question
        else:
            assert ranked and ranked[0][1].id == expected, (question, ranked[:3])


def test_faq_response_is_local_bounded_and_cited():
    result = response("où déposer une facture", FAQ_ENTRIES)
    assert result["mode"] == "faq_local"
    assert result["retrieved_passages"] == 1
    assert result["citations"][0]["id"].startswith("KB-")
    assert result["estimated_tokens"] > 0
    assert len(result["citations"]) == 1
    assert result["gemini"] == {"called": False, "reason": "local_answer"}


def test_faq_complexity_routes_without_forcing_gemini():
    assert len(FAQ_ENTRIES) >= 35
    assert complexity("où déposer une facture") == "simple"
    assert complexity("compare les commandes et explique les contradictions entre plusieurs documents") == "complex"
    result = response("compare les commandes et explique les contradictions entre plusieurs documents", FAQ_ENTRIES)
    assert result["gemini"]["called"] is False


def test_document_partner_matching_does_not_accept_short_substrings():
    from app.contextual_verification import _same_partner
    assert _same_partner("Atlas Textile SARL", "Atlas Textile")
    assert not _same_partner("Atlas", "Atlas Textile")
    assert not _same_partner("Textile Nord", "Textile Sud")


def test_faq_refuses_unknown_sensitive_request_without_invention():
    result = response("comment récupérer mon mot de passe administrateur", FAQ_ENTRIES)
    assert result["destination"] is None
    assert not result["citations"]
    assert "procédure vérifiée" in result["answer"]
