"""French training-only templates based on public commercial document fields."""
import hashlib
import random

# Field conventions: OASIS UBL 2.3 DespatchAdvice and TransportExecutionPlan.
TEMPLATES = {
    "Bon de livraison": (
        "BORDEREAU DE REMISE\nExpédition {ref}\nLivré à {client}\nCommande {po}\n"
        "Article {item} | expédié {qty} pièces | {boxes} colis\nRéserves du destinataire __________",
        "BON DE LIVRAISON\nN° BL-{ref}\nDestinataire {client}\nRéférence de facture FAC-{po}\n"
        "Désignation {item} | quantité livrée {qty}\nContrôle des colis {boxes}\nÉmargement",
        "AVIS D’EXPÉDITION\nDestinataire {client}\nRéférence livraison {ref}\n"
        "Expédié sur commande {po}\n{boxes} colis contenant {qty} pièces de {item}",
    ),
    "Document transport": (
        "LETTRE DE VOITURE\nExpéditeur Dépôt de l’Est\nDestinataire {client}\n"
        "Enlèvement à Lyon | livraison à Rouen\nEnvoi {ref} | {boxes} colis | poids brut {qty} kg\n"
        "Transporteur et immatriculation | réserves",
        "CONNAISSEMENT\nChargeur Dépôt maritime\nConsignataire {client}\n"
        "Port de chargement Marseille | Port de déchargement Tanger\n"
        "N° de conteneur {ref} | marchandises {item} | masse brute {qty} kg",
        "FEUILLE DE ROUTE MARCHANDISES\nTrajet Lille - Casablanca\n"
        "Expéditeur Exploitation Nord | destinataire {client}\n"
        "Prise en charge {ref}, {boxes} colis, {qty} kg\nConducteur et véhicule",
    ),
}


def training_examples(per_template):
    rng = random.Random(5911)
    for label, templates in TEMPLATES.items():
        for index, pattern in enumerate(templates):
            for sequence in range(per_template):
                body = pattern.format(ref=rng.randrange(10000, 99999), po=rng.randrange(1000, 9999),
                                      qty=rng.randrange(15, 800), boxes=rng.randrange(1, 20),
                                      client=rng.choice(("Atelier Acacia", "Maison des Rives", "Bastide Distribution")),
                                      item=rng.choice(("Tissu brut", "Bobines", "Accessoires")))
                yield {"label": label, "lot": "train", "language": "fr", "format": "synthetic_template",
                       "source": "https://docs.oasis-open.org/ubl/UBL-2.3.html", "synthetic": True,
                       "template": f"{label}:{index}", "doc_id": f"{index}:{sequence}",
                       "text": body, "text_sha256": hashlib.sha256(body.encode()).hexdigest()}
