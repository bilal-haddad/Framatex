"""Cohérence entre le titre d'un document, son contenu et les champs extraits.

Analyse locale, déterministe et explicable : le titre (première ligne lue) et le nom
du fichier sont confrontés aux indices relevés dans le reste du contenu. Une
contradiction n'est jamais tranchée automatiquement : le type probable n'est
proposé que si les preuves de contenu sont nettes, et la décision reste humaine.
"""
from __future__ import annotations

import re
from pathlib import Path

from .intake import KINDS, normalized

# Indices de contenu (texte normalisé : minuscules, sans accents). Chaque libellé ne compte qu'une fois.
SIGNALS = {
    "Facture": (
        ("montant à payer", r"\b(?:montant|total)\s+(?:ht|ttc|net|a payer|du|facture)\b|\bnet a payer\b|\bmontant total\b"),
        ("TVA", r"\btva\b|\bvat\b|\bhors taxes?\b"),
        ("prix", r"\bprix\s+(?:unitaire|total)\b"),
        ("conditions de paiement", r"\becheance\b|\bconditions de (?:paiement|reglement)\b|\bmode de (?:paiement|reglement)\b"),
        ("coordonnées bancaires", r"\b(?:iban|rib|swift|bic)\b"),
        ("numéro de facture", r"\bfacture\s*(?:n|no|numero)\b"),
    ),
    "Bon de livraison": (
        ("mention « bon de livraison »", r"\bbon de livraison\b|\bbl\s*(?:n|no)\b"),
        ("adresse ou date de livraison", r"\b(?:adresse|date|lieu) de livraison\b|\blivre le\b"),
        ("quantité livrée", r"\b(?:quantite|qte) livree\b"),
        ("transport", r"\btransporteur\b|\bchauffeur\b|\bvehicule\b|\bimmatriculation\b"),
        ("colisage", r"\bcolis\b|\bpalettes?\b|\bcartons?\b|\bpoids (?:brut|net)\b"),
        ("signature du destinataire", r"\bsignature (?:du )?(?:destinataire|receptionnaire|client)\b|\breceptionne par\b|\bbon pour reception\b"),
    ),
    "Bon de réception": (
        ("mention « bon de réception »", r"\bbon de reception\b"),
        ("quantité reçue", r"\b(?:quantite|qte) recue\b"),
        ("contrôle à réception", r"\bcontrole (?:a la )?reception\b|\breserves? (?:a la )?reception\b"),
    ),
    "Commande client": (
        ("mention « bon de commande »", r"\bbon de commande\b|\bpurchase order\b"),
        ("quantité commandée", r"\b(?:quantite|qte) commandee\b"),
        ("livraison souhaitée", r"\bdate de livraison (?:souhaitee|prevue|demandee)\b"),
    ),
}
# Champs extraits qui confirment un type (preuve indépendante des mots-clés).
FIELD_SIGNALS = {"Facture": {"montant_total": "montant total", "montant": "montant", "prix_total": "prix total",
                             "prix_unitaire": "prix unitaire"},
                 "Bon de livraison": {"quantite_livree": "quantité livrée"},
                 "Commande client": {"quantite_commandee": "quantité commandée"}}
# Pièces dont l'absence de certains indices contredit le titre.
ESSENTIALS = {"Facture": ({"montant à payer", "TVA", "prix", "montant total", "montant", "prix total", "prix unitaire"},
                          "Aucun montant ni aucune TVA n'ont été détectés.")}
DOMAIN = {"Facture": "facturation", "Bon de livraison": "livraison", "Bon de réception": "réception",
          "Commande client": "commande"}
ARTICLE = {"Facture": "une facture", "Bon de livraison": "un bon de livraison",
           "Bon de réception": "un bon de réception", "Commande client": "une commande client"}
MIN_TEXT = 60


def _declared(filename: str, text: str) -> tuple[str | None, str | None, str]:
    """Type annoncé par le titre (première ligne non vide), à défaut par le nom du fichier."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    heading = lines[0][:160] if lines else ""
    for source, value in (("titre", heading), ("nom du fichier", Path(filename).stem)):
        value_n = normalized(value)
        for kind, _, keywords in KINDS:
            if kind in SIGNALS and any(re.search(rf"\b{re.escape(normalized(term))}\b", value_n) for term in keywords[:2]):
                return kind, source, heading if source == "titre" else Path(filename).name
    return None, None, heading


def _content_hits(text: str, fields: list[dict], skip_heading: bool) -> dict[str, list[str]]:
    lines = [line for line in text.splitlines() if line.strip()]
    body = normalized("\n".join(lines[1:] if skip_heading else lines))
    present = {item.get("key") for item in fields if item.get("status") != "ambiguous"}
    hits = {}
    for kind, signals in SIGNALS.items():
        found = [label for label, pattern in signals if re.search(pattern, body)]
        found += [label for key, label in FIELD_SIGNALS.get(kind, {}).items() if key in present and label not in found]
        hits[kind] = found
    return hits


def assess_coherence(filename: str, text: str, fields: list[dict], classification: dict) -> dict:
    declared, source, label = _declared(filename, text)
    hits = _content_hits(text, fields, skip_heading=source == "titre")
    ranked = sorted(hits.items(), key=lambda item: len(item[1]), reverse=True)
    (top, top_hits), (_, second_hits) = ranked[0], ranked[1]
    probable = top if len(top_hits) >= 3 and len(top_hits) - len(second_hits) >= 2 else None
    usable = len(normalized(text)) >= MIN_TEXT
    reasons, contradiction = [], False
    if declared and usable:
        declared_hits = hits.get(declared, [])
        other = top if top != declared and len(top_hits) >= 2 and len(top_hits) > len(declared_hits) else None
        essentials = ESSENTIALS.get(declared)
        missing = bool(essentials and not set(declared_hits) & essentials[0])
        contradiction = bool(other or (missing and any(len(found) >= 2 for kind, found in hits.items() if kind != declared)))
        if contradiction:
            what = "intitulé" if source == "titre" else "nommé"
            sentences = [f"Le document est {what} {declared}"
                         + (f", mais son contenu présente principalement des informations de {DOMAIN[other]}." if other
                            else ", mais son contenu ne présente pas les informations attendues.")]
            if missing:
                sentences.append(essentials[1])
            if probable and probable != declared:
                sentences.append(f"Le document pourrait correspondre à {ARTICLE[probable]}.")
            else:
                sentences.append("Les preuves ne suffisent pas à identifier un autre type avec certitude.")
            sentences.append("Vérification humaine requise.")
            reasons.append(f"{source.capitalize()} : « {label} » → {declared}")
            for kind, found in ranked:
                if found or kind == declared:
                    reasons.append(f"Indices de {DOMAIN[kind]} dans le contenu : " + (", ".join(found) if found else "aucun"))
            return {"declared_type": declared, "declared_source": source, "declared_label": label,
                    "probable_type": probable if probable != declared else None,
                    "probable_folder": _folder(probable) if probable and probable != declared else None,
                    "contradiction": True, "message": " ".join(sentences), "reasons": reasons, "content_hits": hits}
    # Pas de contradiction : expliquer pourquoi le classement reste incertain, le cas échéant.
    suggestions = classification.get("suggestions", [])
    if not usable:
        message = "Type à vérifier : aucun texte exploitable n'a pu être lu dans ce fichier."
    elif classification.get("decisive"):
        message = ""
    elif not suggestions:
        message = "Type à vérifier : aucun intitulé ni indice caractéristique d'un type documentaire n'a été trouvé dans le contenu."
    elif classification.get("ambiguous") and len(suggestions) > 1:
        message = (f"Type à vérifier : les indices se partagent entre {suggestions[0]['doc_type']} et "
                   f"{suggestions[1]['doc_type']}.")
    else:
        found = ", ".join(item["match"] for item in suggestions[0].get("evidence", [])[:3])
        message = f"Type à vérifier : indices insuffisants pour confirmer {suggestions[0]['doc_type']} (repéré : {found})."
    if message:
        reasons = [f"Indices de {DOMAIN[kind]} dans le contenu : {', '.join(found)}" for kind, found in ranked if found]
    return {"declared_type": declared, "declared_source": source, "declared_label": label,
            "probable_type": None, "probable_folder": None, "contradiction": False,
            "message": message, "reasons": reasons, "content_hits": hits}


def _folder(kind: str | None) -> str | None:
    return next((folder for name, folder, _ in KINDS if name == kind), None)


def apply(classification: dict, coherence: dict) -> dict:
    """Une contradiction rend le classement non décisif ; le type probable, s'il est établi,
    est proposé en premier avec ses preuves de contenu. Rien n'est appliqué automatiquement."""
    if not coherence.get("contradiction"):
        return classification
    suggestions = list(classification.get("suggestions", []))
    probable = coherence.get("probable_type")
    if probable:
        found = coherence["content_hits"].get(probable, [])
        existing = next((item for item in suggestions if item["doc_type"] == probable), None)
        suggestions = [item for item in suggestions if item is not existing]
        evidence = [{"source": "contenu", "match": label} for label in found[:4]]
        suggestions.insert(0, {"doc_type": probable, "folder": coherence["probable_folder"], "evidence": evidence,
                               "reason": " · ".join(f"contenu : {label}" for label in found[:4]),
                               "confidence": min(.74, (existing or {}).get("confidence", .5)),
                               "confidence_label": "à vérifier"})
    return {**classification, "suggestions": suggestions[:3], "decisive": False, "ambiguous": False,
            "status": "contradictory"}
