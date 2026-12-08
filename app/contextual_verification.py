"""Contrôles documentaires déterministes, explicables et non bloquants.

Ce module ne classe, ne déplace, ne supprime ni ne valide un document. Il
produit des constats bornés à partir du contenu déjà lu localement et du contexte
autorisé de la commande. Les décisions restent humaines.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from .business_memory_routes import note_visible
from .document_intake import canonical_type
from .intake import normalized
from .internal_models import BusinessPartner, ExperienceNote, LaunchOperations, LaunchPartner


REQUIRED_FIELDS = {
    "Commande client": ("reference_commande", "client", "quantite_commandee"),
    "Bon de livraison": ("reference_commande", "quantite_livree"),
    "Bon de réception": ("reference_commande",),
    "Facture": ("reference_commande", "montant_total"),
    "Fiche de prix": ("reference_article",),
    "Fiche d’emploi": ("reference_article",),
    "Pièce douanière": ("reference_commande",),
}


def _finding(code: str, level: str, title: str, evidence: list[str], recommendation: str) -> dict:
    return {"code": code, "level": level, "title": title, "evidence": evidence[:4],
            "recommendation": recommendation, "requires_human_review": level in {"warning", "critical"}}


def _fields(analysis: dict) -> dict[str, dict]:
    return {str(item.get("key")): item for item in analysis.get("fields", [])
            if item.get("key") and item.get("value") and item.get("status") != "ambiguous"}


def _same(left: str | None, right: str | None) -> bool:
    return bool(left and right and normalized(left) == normalized(right))


def _same_partner(left: str | None, right: str | None) -> bool:
    """Match a name without accepting arbitrary substring collisions.

    The previous ``left in right`` rule treated ``Atlas`` and ``Atlas Textile``
    as the same company. We now remove only common legal suffixes and permit a
    short-name variant only when at least two substantial tokens are shared (or
    one distinctive token of six characters or more). Ambiguous names abstain.
    """
    suffixes = {"sa", "sarl", "sas", "sasu", "eurl", "ltd", "limited", "inc", "llc", "gmbh"}

    def parts(value: str | None) -> set[str]:
        value = normalized(value or "")
        return {item for item in re.findall(r"[a-z0-9]{3,}", value) if item not in suffixes}

    left_tokens, right_tokens = parts(left), parts(right)
    if not left_tokens or not right_tokens:
        return False
    if left_tokens == right_tokens:
        return True
    shared = left_tokens & right_tokens
    # One shared generic token (for example ``Textile``) is not enough to
    # establish that two legal entities are identical.
    return len(shared) >= 2


def _decimal(value: str | None) -> Decimal | None:
    if not value:
        return None
    try:
        return Decimal(str(value).replace(" ", "").replace("\u202f", "").replace(",", "."))
    except InvalidOperation:
        return None


def _known_references(launch, operations) -> dict[str, list[str]]:
    return {
        "reference_commande": [item for item in (launch.order_ref,
            getattr(operations, "client_order_ref", None), getattr(operations, "provisional_ref", None),
            getattr(operations, "definitive_ref", None), getattr(operations, "of_number", None)) if item],
        "reference_article": [item for item in (getattr(operations, "article", None),) if item],
        "numero_lancement": [item for item in (launch.orli_ref, getattr(operations, "of_number", None)) if item],
    }


def _visible_partner_vigilances(db: Session, user, launch, text: str) -> list[dict]:
    """Only include notes already visible through the existing memory ACL."""
    partner_ids = db.scalars(select(LaunchPartner.partner_id).where(LaunchPartner.launch_id == launch.id)).all()
    if not partner_ids:
        return []
    partners = db.scalars(select(BusinessPartner).where(BusinessPartner.id.in_(partner_ids))).all()
    result = []
    content = normalized(text)
    for partner in partners:
        if not partner.normalized_name or partner.normalized_name not in content:
            continue
        notes = db.scalars(select(ExperienceNote).where(
            ExperienceNote.partner_id == partner.id,
            ExperienceNote.status == "open",
            ExperienceNote.importance.in_(("important", "critique")),
        )).all()
        if any(note_visible(db, user, note) for note in notes):
            result.append({"partner": partner.name, "party_type": partner.party_type,
                           "count": sum(note_visible(db, user, note) for note in notes)})
    return result


def _expected_parties(db: Session, launch, operations) -> dict[str, list[str]]:
    """Known parties of this launch, without exposing unrelated partner records."""
    partner_ids = db.scalars(select(LaunchPartner.partner_id).where(LaunchPartner.launch_id == launch.id)).all()
    partners = db.scalars(select(BusinessPartner).where(BusinessPartner.id.in_(partner_ids))).all() if partner_ids else []
    return {
        "client": [item for item in [launch.client_name, *[p.name for p in partners if p.party_type == "client"]] if item],
        "fournisseur": [p.name for p in partners if p.party_type == "fournisseur"],
        "atelier": [item for item in [getattr(operations, "workshop", None), *[p.name for p in partners if p.party_type == "atelier"]] if item],
    }


def assess(db: Session, user, launch, analysis: dict, *, folder: str, doc_type: str,
           relationships: list[dict] | None = None) -> dict:
    """Return a bounded, evidence-backed recommendation for one chosen case."""
    findings: list[dict] = []
    fields = _fields(analysis)
    classification = analysis.get("classification", {})
    suggestion = (classification.get("suggestions") or [None])[0]
    if suggestion and classification.get("decisive") and doc_type and (
            canonical_type(suggestion["doc_type"]) != canonical_type(doc_type) or suggestion["folder"] != folder):
        evidence = [f"Type détecté : {suggestion['doc_type']} ({suggestion['folder']})."]
        evidence.extend(f"{item['source']} : {item['match']}" for item in suggestion.get("evidence", []))
        findings.append(_finding("document_type_mismatch", "critical", "Case documentaire possiblement incorrecte",
            evidence, "Relire les indices puis reclassez le document ou confirmez explicitement votre choix."))
    coherence = analysis.get("coherence") or {}
    if coherence.get("contradiction"):
        findings.append(_finding("title_content_contradiction", "critical", "Titre et contenu contradictoires",
            [coherence["message"], *coherence.get("reasons", [])],
            "Lisez le document original : confirmez le type choisi ou reclassez-le ; aucune correction n'est automatique."))
        probable = coherence.get("probable_type")
        if probable and doc_type and canonical_type(probable) != canonical_type(doc_type):
            findings.append(_finding("expected_type_contradiction", "critical", "Contenu différent de la pièce attendue",
                [f"Case choisie : {doc_type}.", f"Contenu : {probable} probable."],
                "Vérifiez que le fichier correspond bien à la case documentaire choisie."))
    elif not classification.get("decisive"):
        findings.append(_finding("classification_abstained", "info", "Type documentaire non confirmé",
            [coherence.get("message") or "Les indices locaux ne permettent pas une identification suffisamment fiable.",
             *coherence.get("reasons", [])],
            "Vérifiez le document source ; aucune proposition n'est appliquée automatiquement."))

    operations = db.get(LaunchOperations, launch.id)
    for key, expected in _known_references(launch, operations).items():
        field = fields.get(key)
        if field and expected and not any(_same(field["value"], item) for item in expected):
            findings.append(_finding("reference_mismatch", "critical", "Référence incompatible avec la commande",
                [f"Document : {field['value']}", "Commande : " + ", ".join(expected[:3]),
                 field.get("source_excerpt", "")],
                "Vérifiez l'appartenance à la commande avant toute validation ou reclassement."))

    # A party written in the document is compared only to partners already
    # associated with this launch. The message intentionally does not disclose
    # the expected partner name to a restricted collaborator.
    for field_name, expected in _expected_parties(db, launch, operations).items():
        field = fields.get(field_name)
        if field and expected and not any(_same_partner(field["value"], party) for party in expected):
            findings.append(_finding("partner_mismatch", "warning", "Partenaire incompatible avec la commande",
                [f"Document : {field['value']}", f"Aucune correspondance avec le {field_name} associé à cette commande.",
                 field.get("source_excerpt", "")],
                "Vérifiez le client, fournisseur ou atelier dans le document et la fiche commande avant de poursuivre."))

    for key in REQUIRED_FIELDS.get(doc_type, ()):
        if key not in fields:
            findings.append(_finding("required_information_missing", "warning", "Information attendue non repérée",
                [f"Champ attendu pour « {doc_type} » : {key.replace('_', ' ')}.",
                 "Le constat repose sur l'extraction locale limitée, pas sur une absence certaine."],
                "Contrôlez le document original et complétez/validez manuellement si l'information est présente."))

    if operations and operations.quantity_launched:
        quantity = next((fields.get(key) for key in ("quantite_commandee", "quantite_produite", "quantite") if fields.get(key)), None)
        actual = _decimal(quantity.get("normalized_value") or quantity.get("value")) if quantity else None
        if actual is not None and actual != Decimal(operations.quantity_launched):
            findings.append(_finding("quantity_difference", "warning", "Quantité différente de la fiche commande",
                [f"Document : {actual}", f"Fiche commande : {operations.quantity_launched}",
                 quantity.get("source_excerpt", "")],
                "Contrôlez l'unité, la version et la nature de la quantité avant de conclure à un écart."))

    limits = analysis.get("limitations", [])
    uncertain = analysis.get("uncertain_fields", [])
    if limits or uncertain:
        evidence = [item.get("message", item.get("code", "limitation")) for item in limits]
        if uncertain:
            evidence.append("Champs incertains : " + ", ".join(uncertain[:6]))
        findings.append(_finding("extraction_uncertain", "warning", "Extraction à confirmer", evidence,
            "Ne validez aucune valeur extraite sans relire l'original."))

    sources = analysis.get("sources", [])
    table_sources = [item for item in sources if item.get("table") or item.get("sheet")]
    if table_sources and not any(item.get("key") in {"quantite", "quantite_commandee", "quantite_livree", "prix_total", "montant_total"} for item in fields.values()):
        findings.append(_finding("table_not_verified", "info", "Tableau détecté mais non interprété intégralement",
            ["Le fichier contient des lignes de tableau ; aucune reconstruction de colonnes n'est déduite automatiquement."],
            "Vérifiez les colonnes et les totaux dans le document source."))

    for relationship in relationships or []:
        if relationship.get("kind") in {"exact_duplicate", "potential_duplicate"}:
            exact = relationship.get("kind") == "exact_duplicate"
            findings.append(_finding("possible_duplicate", "warning",
                "Doublon exact dans cette commande" if exact else "Rapprochement documentaire détecté",
                list(relationship.get("evidence", [])),
                "Annulez le dépôt, consultez le document existant ou justifiez la conservation du doublon."
                if exact else "Choisissez explicitement une nouvelle version, un document distinct ou la conservation justifiée."))
            break

    for vigilance in _visible_partner_vigilances(db, user, launch, analysis.get("extracted_text", "")):
        findings.append(_finding("business_memory_vigilance", "warning", "Vigilance mémoire métier pertinente",
            [f"{vigilance['party_type'].capitalize()} reconnu : {vigilance['partner']}",
             f"{vigilance['count']} vigilance(s) ouverte(s) accessible(s)."],
            "Consultez les retours accessibles avant de poursuivre le contrôle."))

    severity = {"critical": 3, "warning": 2, "info": 1}
    highest = max((severity[item["level"]] for item in findings), default=0)
    status = "review" if highest >= 2 else "abstain" if findings else "consistent"
    return {
        "schema_version": "contextual-verification/v1", "status": status,
        "findings": findings, "requires_human_review": highest >= 2,
        "gemini_eligible": bool(analysis.get("pipeline", {}).get("ai_allowed")),
        "gemini_used": False,
        "notice": "Contrôles déterministes locaux : aucune action sensible n'est exécutée automatiquement.",
    }


def notify_review(db: Session, document, version, verification: dict | None) -> None:
    """A single idempotent, ACL-filtered review notification for material findings."""
    if not verification or not verification.get("requires_human_review"):
        return
    from .internal_notifications import emit_to_folder
    findings = verification.get("findings", [])
    labels = ", ".join(item["title"] for item in findings if item.get("level") in {"critical", "warning"})[:260]
    emit_to_folder(db, launch_id=document.folder.launch_id, source_folder=document.folder.slug,
        target_folder=document.folder.slug, event_key=f"contextual-document-review:{version.id}",
        kind="quality_recheck", title="Contrôle documentaire à examiner",
        message=f"La version {version.number} nécessite une vérification : {labels or 'indices documentaires à examiner'}.",
        action="quality.review")


def merge_gemini(verification: dict, review) -> dict:
    """Attach a cited second opinion without upgrading it to proof or a decision."""
    result = dict(verification or {})
    findings = list(result.get("findings", []))
    for item in review.findings:
        findings.append(_finding(
            "gemini_" + item.code, item.level, item.title,
            [*item.evidence, *item.locations][:4],
            item.recommendation + " (Avis multimodal à confirmer humainement.)",
        ))
    result.update({
        "findings": findings[:40],
        "status": "abstain" if review.abstain else "review" if findings or review.anomalies else result.get("status", "consistent"),
        "requires_human_review": True,
        "gemini_used": True,
        "gemini_review": review.model_dump(mode="json"),
        "notice": "Contrôles locaux et avis multimodal : aucune action sensible n'est exécutée automatiquement.",
    })
    return result
