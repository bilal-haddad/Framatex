"""Doublons exacts au dépôt direct : même périmètre que le dépôt guidé (duplicate_scope).

Comparaison sur tout le Dossier Jaune de la commande (lancements de même référence,
quatre sous-dossiers), documents et versions actifs uniquement. Un doublon courant
correspond à la version courante d'un autre document ; une version antérieure non
supprimée est une correspondance historique. Le résultat est présenté selon les
habilitations du déposant (aucun nom, contenu ni téléchargement d'une pièce restreinte)."""
from .duplicate_scope import exact_duplicates, public
from .models import Launch


def duplicates(db, user, launch_id, folder_slug, digest, exclude_id=None, historical=False):
    launch = db.get(Launch, launch_id)
    rows = []
    for item in exact_duplicates(db, user, launch, digest, exclude_id):
        if item["historical"] != historical:
            continue
        item = public(item)
        if item["access"] == "full":
            item.update(document_id=item["candidate_document_id"], version=item["candidate_version"], sha256=digest)
        rows.append(item)
    return rows
