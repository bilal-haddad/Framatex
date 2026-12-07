"""Knowledge base for the authenticated FRAMATEX intelligent FAQ.

The FAQ is deliberately deterministic: entries describe capabilities that are
already present in the application, carry the permission needed to expose
them, and point to an existing screen. It is the retrieval layer for simple
questions; the business chatbot remains a separate, data-backed experience.
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import re
from unicodedata import combining, normalize


@dataclass(frozen=True)
class FAQEntry:
    id: str
    category: str
    category_label: str
    question: str
    keywords: tuple[str, ...]
    answer: str
    steps: tuple[str, ...]
    destination: str
    area: str | None = None
    folder: str | None = None
    permission: str = "launch.read"


FAQ_ENTRIES: tuple[FAQEntry, ...] = (
    FAQEntry("orders-create", "commandes", "Commandes et lancements", "Comment créer une commande ?",
             ("creer commande", "nouveau dossier", "ouvrir lancement", "ajouter commande"),
             "Depuis Dossiers jaunes, créez un lancement. Les quatre sous-dossiers sont préparés automatiquement et les champs non renseignés restent vides.",
             ("Ouvrez Dossiers jaunes.", "Cliquez sur Nouveau dossier.", "Renseignez les champs connus puis enregistrez."), "launches"),
    FAQEntry("orders-edit", "commandes", "Commandes et lancements", "Comment modifier une commande ?",
             ("modifier commande", "changer dossier", "editer lancement", "corriger commande", "corriger un dossier"),
             "Ouvrez la commande concernée puis utilisez sa fiche de commande. La modification est enregistrée dans l’historique.",
             ("Ouvrez Dossiers jaunes.", "Sélectionnez la commande.", "Modifiez la fiche puis cliquez sur Enregistrer."), "detail", "workflow"),
    FAQEntry("orders-status", "commandes", "Commandes et lancements", "Où voir le statut d’une commande ?",
             ("statut commande", "voir statut", "ou voir statut", "etat commande", "etat lancement", "avancement lancement", "phase dossier"),
             "Le statut est visible dans la liste des Dossiers jaunes et dans la fiche de la commande.",
             ("Ouvrez Dossiers jaunes.", "Recherchez la référence ou le client.", "Consultez le statut affiché dans la fiche."), "launches"),
    FAQEntry("folders-four", "sous-dossiers", "Sous-dossiers", "Quels sont les quatre sous-dossiers ?",
             ("quatre sous dossiers", "couleurs dossier", "jaune rose bleu vert", "rubriques dossier"),
             "Chaque lancement comporte les sous-dossiers jaune, rose, bleu et vert. Leur contenu est filtré par habilitation.",
             ("Ouvrez une commande.", "Choisissez le sous-dossier autorisé.", "Les sous-dossiers interdits restent inaccessibles."), "detail"),
    FAQEntry("folders-restricted", "sous-dossiers", "Sous-dossiers", "Pourquoi un sous-dossier n’apparaît-il pas ?",
             ("sous dossier interdit", "acces dossier", "dossier invisible", "dossier absent", "bleu absent", "habilitation sous dossier"),
             "L’affichage dépend de votre affectation et de l’action document.read pour la commande concernée. Une absence d’accès ne révèle pas son contenu.",
             ("Vérifiez la commande sélectionnée.", "Demandez à un administrateur de contrôler la matrice d’habilitations.", "Reconnectez-vous après une modification de droits."), "detail", "access"),
    FAQEntry("documents-upload", "documents", "Documents et versions", "Comment déposer un document ?",
             ("deposer document", "ajouter piece", "ajouter fichier", "importer fichier", "televerser document"),
             "Ouvrez le bon sous-dossier puis utilisez Déposer un document. Le fichier est conservé, identifié et soumis aux contrôles documentaires applicables.",
             ("Ouvrez la commande.", "Choisissez un sous-dossier accessible.", "Cliquez sur Déposer, sélectionnez le fichier et confirmez."), "detail", "documents"),
    FAQEntry("documents-invoice", "documents", "Documents et versions", "Où déposer une facture ?",
             ("deposer facture", "classer facture", "facture sous dossier", "factur"),
             "Les factures se déposent dans le sous-dossier vert, si vous disposez de l’habilitation de lecture et de dépôt sur cette commande.",
             ("Ouvrez la commande concernée.", "Sélectionnez le sous-dossier vert.", "Déposez la facture et vérifiez son type documentaire."), "detail", "documents", "vert", "document.read"),
    FAQEntry("documents-delivery", "documents", "Documents et versions", "Où classer un bon de livraison ?",
             ("bon livraison", "bordereau livraison", "preuve reception", "classer livraison"),
             "Un bon de livraison se classe dans le sous-dossier rose. Vérifiez la commande et la nature réelle du document avant de confirmer.",
             ("Ouvrez le sous-dossier rose.", "Déposez le fichier.", "Contrôlez l’identification avant toute validation."), "detail", "documents", "rose", "document.read"),
    FAQEntry("documents-search", "documents", "Documents et versions", "Comment retrouver une pièce ?",
             ("retrouver document", "retrouver fichier", "rechercher piece", "chercher fichier", "recherche documentaire"),
             "Utilisez la Recherche documentaire pour retrouver les documents accessibles par titre, référence et contenu indexé.",
             ("Ouvrez Recherche documentaire.", "Saisissez un mot ou une référence.", "Ouvrez un résultat autorisé pour consulter sa version."), "search", "documents"),
    FAQEntry("documents-version", "documents", "Documents et versions", "Comment déposer une nouvelle version ?",
             ("nouvelle version", "remplacer document", "version suivante", "actualiser piece"),
             "Depuis le document courant, utilisez l’action de nouvelle version. L’ancienne version reste dans l’historique.",
             ("Ouvrez le document courant.", "Choisissez Nouvelle version.", "Sélectionnez le fichier puis confirmez le dépôt."), "detail", "documents"),
    FAQEntry("documents-delete", "documents", "Documents et versions", "Comment supprimer un document ?",
             ("supprimer document", "supprimer piece", "retirer piece", "corbeille document", "mettre corbeille"),
             "La suppression passe par la corbeille et conserve la traçabilité. Elle nécessite l’habilitation correspondante et une confirmation humaine.",
             ("Ouvrez le document.", "Choisissez Supprimer.", "Confirmez puis vérifiez la corbeille."), "detail", "documents"),
    FAQEntry("validation-checklist", "controles", "Contrôles et validations", "Comment voir la complétude documentaire ?",
             ("completude", "pieces manquantes", "checklist", "checklist documentaire", "documents obligatoires"),
             "La complétude est calculée à partir des exigences configurées pour la commande et des droits de lecture de votre sous-dossier.",
             ("Ouvrez la commande.", "Accédez à Contrôles ou à la checklist.", "Consultez les pièces manquantes et les validations en attente."), "detail", "workflow"),
    FAQEntry("validation-document", "controles", "Contrôles et validations", "Comment valider un document ?",
             ("valider document", "approuver piece", "validation documentaire", "confirmer document"),
             "La validation est une décision métier distincte du dépôt et dépend de document.review sur le sous-dossier concerné.",
             ("Ouvrez Contrôles.", "Examinez la version courante et les alertes.", "Validez ou refusez avec un commentaire si votre habilitation le permet."), "detail", "workflow"),
    FAQEntry("alerts", "controles", "Contrôles et validations", "Où voir les alertes et incohérences ?",
             ("alertes dossier", "incoherence", "ecart documentaire", "anomalie commande", "vigilance"),
             "Les alertes accessibles apparaissent dans Mes actions et dans l’onglet Contrôles de la commande.",
             ("Ouvrez Mes actions.", "Filtrez la commande si nécessaire.", "Ouvrez l’alerte et suivez l’instruction affichée."), "actions", "workflow"),
    FAQEntry("access-matrix", "habilitations", "Habilitations", "Comment modifier une habilitation ?",
             ("modifier habilitation", "matrice acces", "attribuer droit", "droits collaborateur", "permission collaborateur"),
             "Seul un administrateur ou le responsable habilité peut modifier les affectations. Les droits sont vérifiés à chaque requête.",
             ("Ouvrez Administration.", "Sélectionnez le collaborateur et la commande.", "Enregistrez les actions autorisées par sous-dossier."), "admin", "access", permission="admin"),
    FAQEntry("access-qr", "securite", "Sécurité et QR", "Le QR code donne-t-il accès à la commande ?",
             ("qr code acces", "scanner qr", "passeport qr", "qr autorisation"),
             "Non. Le QR code est un lien stable vers le passeport numérique ; l’authentification et les habilitations serveur restent obligatoires.",
             ("Scannez le QR.", "Connectez-vous avec votre compte.", "Le passeport affiche uniquement les données autorisées."), "detail", "paper"),
    FAQEntry("qr-refresh", "securite", "Sécurité et QR", "Une modification est-elle visible avec le même QR ?",
             ("qr actualisation", "meme qr", "modifier commande qr", "qr nouvelle valeur", "actualiser passeport", "passeport actualise"),
             "Oui. Le QR ne contient pas les données métier : le passeport relit PostgreSQL à chaque ouverture ou actualisation.",
             ("Modifiez la commande.", "Conservez le QR existant.", "Scannez-le à nouveau ou utilisez Actualiser."), "detail", "paper"),
    FAQEntry("mail-history", "messagerie", "Messagerie", "Où consulter les emails d’une commande ?",
             ("historique emails", "communications commande", "messages envoyes", "messagerie dossier"),
             "Les communications associées sont consultables dans l’onglet Communications si votre rôle autorise la messagerie.",
             ("Ouvrez la commande.", "Accédez à Communications.", "Vérifiez le statut : accepté par SMTP ne signifie pas reçu."), "messaging", "mail", permission="admin"),
    FAQEntry("mail-draft", "messagerie", "Messagerie", "Comment préparer un brouillon email ?",
             ("creer brouillon", "rediger email", "nouveau message", "ecrire message client"),
             "La Messagerie permet de rédiger et sauvegarder un brouillon sans l’envoyer.",
             ("Ouvrez Messagerie.", "Cliquez sur Nouveau message.", "Renseignez le destinataire et l’objet puis choisissez Enregistrer brouillon."), "messaging", "mail", permission="admin"),
    FAQEntry("ocr", "documents", "OCR et extraction", "Que faire si l’OCR est incertain ?",
             ("ocr incertain", "extraction ocr", "texte mal lu", "corriger extraction"),
             "Une extraction OCR est une aide et ne vaut jamais validation automatique. Vérifiez le document original et confirmez les champs autorisés.",
             ("Ouvrez la version concernée.", "Comparez l’extrait avec le fichier original.", "Corrigez ou confirmez avec la justification requise."), "detail", "documents"),
    FAQEntry("memory", "memoire", "Mémoire métier", "Comment consulter la mémoire métier ?",
             ("memoire metier", "retour experience", "historique fournisseur", "vigilance partenaire", "recommandation client"),
             "La Mémoire métier restitue les retours accessibles sur les clients, fournisseurs et ateliers reconnus.",
             ("Ouvrez Mémoire métier.", "Recherchez le partenaire ou sa référence.", "Consultez le retour original et sa commande source."), "experience", "memory"),
    FAQEntry("chatbot-separate", "aide", "FAQ et chatbot", "Quelle est la différence entre la FAQ et le chatbot métier ?",
             ("faq chatbot difference", "assistant chatbot", "question metier aide"),
             "La FAQ intelligente explique les procédures de l’application. Le chatbot métier répond aux questions sur les données accessibles des commandes et documents.",
             ("Utilisez la FAQ pour savoir comment faire.", "Utilisez le Chatbot métier pour interroger les données.", "Les deux recalculent les habilitations côté serveur."), "chatbot"),
    FAQEntry("local-fallback", "aide", "FAQ et chatbot", "La FAQ fonctionne-t-elle sans Gemini ?",
             ("gemini indisponible", "sans ia", "mode local", "faq hors ligne"),
             "Oui. Les questions couvertes par la base locale reçoivent une réponse déterministe avec source et étapes. Gemini est facultatif.",
             ("Recherchez une question fréquente.", "Formulez votre demande librement.", "Si aucune procédure vérifiée ne correspond, la FAQ demande une reformulation."), "assistant"),
    FAQEntry("notifications", "notifications", "Notifications et actions", "Où consulter mes notifications et actions en attente ?",
             ("cloche notifications", "actions en attente", "notifications non lues", "alerte notification"),
             "La cloche centralise les notifications accessibles et distingue les éléments non lus des actions encore à traiter.",
             ("Ouvrez la cloche dans l’en-tête.", "Consultez les notifications récentes.", "Ouvrez l’action concernée puis réalisez l’intervention demandée."), "notifications", "workflow"),
    FAQEntry("notification-resolution", "notifications", "Notifications et actions", "Quand une notification est-elle résolue ?",
             ("marquer resolue", "notification lue", "action terminee", "resolution notification"),
             "La lecture ne termine pas une action. Elle disparaît des actions en attente uniquement après confirmation effective de l’opération métier.",
             ("Ouvrez l’action depuis la notification.", "Effectuez l’opération autorisée.", "Vérifiez le statut résolu dans l’historique."), "notifications", "workflow"),
    FAQEntry("request-accept", "demandes", "Demandes client", "Comment accepter une demande et créer le Dossier Jaune ?",
             ("accepter demande client", "creer dossier jaune", "demande commande", "accepter et creer"),
             "L’action Accepter et créer le Dossier Jaune traite la demande de façon idempotente, crée les quatre sous-dossiers et conserve le lien avec la demande originale.",
             ("Ouvrez la demande reçue.", "Vérifiez les informations et la mémoire métier accessible.", "Cliquez sur Accepter et créer le Dossier Jaune puis contrôlez la commande créée."), "requests", "workflow", permission="admin"),
    FAQEntry("request-refuse", "demandes", "Demandes client", "Comment refuser une demande client ?",
             ("refuser demande", "demande refusee", "motif refus client"),
             "Le refus nécessite un motif communicable ; la notification de suivi est résolue et la décision est visible dans l’espace Client.",
             ("Ouvrez la demande.", "Choisissez Refuser.", "Saisissez le motif puis confirmez la décision."), "requests", "workflow", permission="admin"),
    FAQEntry("assignment", "habilitations", "Habilitations", "Comment affecter un technicien à une commande ?",
             ("affecter technicien", "attribuer commande", "technicien dossier", "affectation partielle"),
             "L’affectation se fait par commande et sous-dossier. Un technicien ne voit que les rubriques et actions qui lui sont accordées.",
             ("Ouvrez Administration ou la matrice d’accès.", "Sélectionnez la commande et le technicien.", "Enregistrez les sous-dossiers et actions autorisés."), "admin", "access", permission="admin"),
    FAQEntry("document-review", "documents", "Documents et versions", "Comment examiner une alerte de contrôle documentaire ?",
             ("alerte document", "type incompatible", "document mal classe", "verification contextuelle", "contradiction document"),
             "Les contrôles locaux comparent le type, la case choisie, les références, les partenaires, les champs obligatoires et les versions. Une alerte est une recommandation à confirmer, jamais une validation automatique.",
             ("Ouvrez la version et son onglet Contrôles.", "Relisez les indices cités dans le document original.", "Confirmez, corrigez ou demandez une vérification humaine."), "detail", "documents"),
    FAQEntry("duplicate", "documents", "Documents et versions", "Comment traiter un doublon documentaire ?",
             ("doublon fichier", "document identique", "empreinte sha", "version obsolette"),
             "Un rapprochement par empreinte ou contenu signale un doublon potentiel. Le document n’est ni supprimé ni remplacé automatiquement.",
             ("Ouvrez l’alerte de rapprochement.", "Comparez la commande, la version et la source.", "Conservez, versionnez ou envoyez en corbeille après confirmation."), "detail", "documents"),
    FAQEntry("trash-restore", "documents", "Documents et versions", "Comment restaurer un document depuis la corbeille ?",
             ("restaurer document", "corbeille restauration", "recuperer document supprime"),
             "La restauration réactive le document sans effacer son historique et reste soumise à vos habilitations.",
             ("Ouvrez la Corbeille.", "Sélectionnez le document autorisé.", "Cliquez sur Restaurer puis vérifiez sa version courante."), "trash", "documents"),
    FAQEntry("audit-history", "tracabilite", "Historique et traçabilité", "Où consulter l’historique d’une commande ?",
             ("journal audit", "historique modifications", "tracabilite dossier", "qui a modifie"),
             "L’historique conserve les opérations accessibles, leur auteur et leur date ; il ne remplace pas l’accès au contenu confidentiel.",
             ("Ouvrez la commande.", "Accédez à Historique ou Audit.", "Filtrez l’opération et consultez la source autorisée."), "history", "workflow"),
    FAQEntry("client-request-status", "demandes", "Demandes client", "Comment suivre une demande depuis l’espace Client ?",
             ("suivi demande client", "statut demande", "espace client commande"),
             "L’espace Client présente uniquement les demandes et documents partagés avec ce client, sans révéler les éléments internes.",
             ("Connectez-vous à l’espace Client.", "Ouvrez Mes demandes.", "Consultez le statut et les documents explicitement partagés."), "client", "workflow", permission="launch.read"),
    FAQEntry("search-filters", "recherche", "Recherche documentaire", "Comment limiter une recherche documentaire à une commande ?",
             ("filtrer recherche", "recherche par commande", "recherche par sous dossier", "plein texte document"),
             "La recherche plein texte combine les métadonnées, le contenu indexé et les droits de lecture de la commande et du sous-dossier.",
             ("Ouvrez Recherche documentaire.", "Saisissez la référence ou les termes.", "Filtrez la commande puis ouvrez uniquement un résultat autorisé."), "search", "documents"),
    FAQEntry("comments", "collaboration", "Collaboration et commentaires", "Comment ajouter un commentaire interne ?",
             ("commentaire interne", "commenter document", "note equipe", "commentaire commande"),
             "Un commentaire interne reste dans le périmètre FRAMATEX et respecte les droits de lecture de la commande et du sous-dossier.",
             ("Ouvrez la version ou l’élément concerné.", "Choisissez Ajouter un commentaire.", "Rédigez le commentaire puis enregistrez."), "detail", "workflow"),
)


def complexity(question: str) -> str:
    """Classify routing cost without calling an external model."""
    phrase = fold(question)
    if len(_tokens(phrase)) >= 14 or re.search(r"\b(compar|pourquoi|synth|plusieurs|et parmi|contrad|toute[s]? les)\b", phrase):
        return "complex"
    return "simple"


def fold(value: str) -> str:
    return "".join(char for char in normalize("NFKD", value.casefold()) if not combining(char))


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]{3,}", fold(value))}


def search(question: str, entries: tuple[FAQEntry, ...] = FAQ_ENTRIES) -> list[tuple[float, FAQEntry]]:
    """Rank only knowledge-base passages, tolerating accents and small typos."""
    phrase = fold(question).strip()
    query_tokens = _tokens(phrase)
    ranked: list[tuple[float, FAQEntry]] = []
    for entry in entries:
        aliases = (entry.question, *entry.keywords)
        best = 0.0
        for alias in aliases:
            alias_fold = fold(alias)
            alias_tokens = _tokens(alias_fold)
            overlap = len(query_tokens & alias_tokens) / max(1, len(alias_tokens), len(query_tokens))
            fuzzy = SequenceMatcher(None, phrase, alias_fold).ratio()
            token_fuzzy = sum(max((SequenceMatcher(None, token, candidate).ratio() for candidate in alias_tokens), default=0)
                              for token in query_tokens) / max(1, len(query_tokens))
            score = max(overlap, fuzzy * 0.82 if fuzzy >= 0.65 else 0, token_fuzzy * 0.75 if token_fuzzy >= 0.70 else 0)
            if alias_fold and alias_fold in phrase:
                score = max(score, 0.94)
            best = max(best, score)
        if best >= 0.34:
            ranked.append((best, entry))
    return sorted(ranked, key=lambda item: (-item[0], item[1].id))


def categories(entries: tuple[FAQEntry, ...] = FAQ_ENTRIES) -> list[dict[str, object]]:
    seen: dict[str, dict[str, object]] = {}
    for entry in entries:
        row = seen.setdefault(entry.category, {"id": entry.category, "label": entry.category_label, "count": 0})
        row["count"] = int(row["count"]) + 1
    return list(seen.values())


def response(question: str, entries: tuple[FAQEntry, ...], ranked_override=None) -> dict:
    """Render a bounded retrieval result without inventing application facts."""
    ranked = ranked_override if ranked_override is not None else search(question, entries)
    if not ranked:
        return {
            "title": "Question à préciser",
            "answer": "Aucune procédure vérifiée de la FAQ ne correspond. Reformulez avec une rubrique, une action ou une référence de commande.",
            "mode": "faq_local",
            "source": "FAQ intelligente · aucune source suffisamment pertinente",
            "citations": [], "retrieved_passages": 0, "estimated_tokens": 0,
            "destination": None, "requires_human_action": True, "complexity": complexity(question),
            "gemini": {"called": False, "reason": "no_relevant_passage"},
        }
    score, entry = ranked[0]
    if score < 0.50:
        suggestions = [item.question for _, item in ranked[:3]]
        return {
            "title": "Question à préciser",
            "answer": "Je n’ai pas assez de preuves pour choisir une procédure. Questions proches : " + " · ".join(suggestions),
            "mode": "faq_clarification", "source": "FAQ intelligente · recherche locale",
            "citations": [], "retrieved_passages": len(ranked[:3]),
            "estimated_tokens": sum(len(item.answer.split()) for _, item in ranked[:3]) // 4,
            "destination": None, "requires_human_action": True, "complexity": complexity(question),
            "gemini": {"called": False, "reason": "low_confidence"},
        }
    if len(ranked) > 1 and ranked[1][0] >= score - 0.045 and ranked[1][0] >= 0.64:
        return {
            "title": "Question ambiguë",
            "answer": "Plusieurs procédures vérifiées correspondent. Choisissez une formulation plus précise : " +
                      " · ".join(item.question for _, item in ranked[:3]),
            "mode": "faq_clarification", "source": "FAQ intelligente · ambiguïté détectée",
            "citations": [], "retrieved_passages": min(3, len(ranked)), "estimated_tokens": 0,
            "destination": None, "requires_human_action": True, "complexity": complexity(question),
            "gemini": {"called": False, "reason": "ambiguous"},
        }
    citation_id = f"KB-{entry.id}"
    citations = [{"id": citation_id, "label": entry.question, "destination": entry.destination,
                  "area": entry.area, "folder": entry.folder}]
    items = [{"text": entry.answer, "source_id": citation_id}]
    steps = [{"text": step, "source_id": citation_id} for step in entry.steps]
    sections = [{"title": "Réponse vérifiée", "items": items, "ordered": False, "note": None, "comparison": False},
                {"title": "Étapes à suivre", "items": steps, "ordered": True, "note": None, "comparison": False}]
    rendered = entry.answer + " " + " ".join(entry.steps)
    return {
        "title": entry.question, "answer": entry.answer, "sections": sections,
        "mode": "faq_local", "source": "FAQ intelligente · base locale vérifiée",
        "citations": citations, "retrieved_passages": 1,
        "estimated_tokens": max(1, len(rendered.split()) // 4),
        "destination": entry.destination, "area": entry.area, "folder": entry.folder,
        "requires_human_action": True, "complexity": complexity(question),
        "gemini": {"called": False, "reason": "local_answer"},
    }
