"""Doublons exacts (SHA-256) limités au Dossier Jaune de la commande.

Périmètre de recherche : tous les lancements portant la même référence de commande
(ou le seul lancement s'il n'en a pas), leurs quatre sous-dossiers, documents et
versions actifs. La recherche est technique et ne dépend pas de ce que voit le
déposant ; la présentation du résultat, elle, suit strictement ses habilitations :

* accès complet (consulter le document + consulter les contrôles du sous-dossier) :
  sous-dossier, case, nom, version, date, consultation ;
* consultation sans les contrôles : sous-dossier et case, sans nom, version ni lien ;
* aucun droit : simple avertissement, sans aucune métadonnée.

Une commande indépendante n'est jamais comparée. Les autres usages de SHA-256
(intégrité des fichiers, versions d'un même document) ne passent pas par ici.
"""
from __future__ import annotations

import hashlib

from sqlalchemy import func, select, text

from .active_documents import current_version
from .models import Document, DocumentVersion, Folder, Launch

FOLDER_LABELS = {"jaune": "Jaune", "rose": "Rose", "bleu": "Bleu", "vert": "Vert"}
RESTRICTED_MESSAGE = ("Un fichier identique existe déjà dans cette commande, dans un emplacement auquel "
                      "vous n'avez pas accès. Contactez le responsable habilité de la commande.")


def order_key(launch: Launch) -> str:
    reference = " ".join((launch.order_ref or "").split()).casefold()
    return f"order:{reference}" if reference else f"launch:{launch.id}"


def order_launches(db, launch: Launch) -> list[Launch]:
    reference = " ".join((launch.order_ref or "").split())
    if not reference:
        return [launch]
    rows = db.scalars(select(Launch).where(func.lower(func.trim(Launch.order_ref)) == reference.casefold())).all()
    return sorted({row.id: row for row in [launch, *rows]}.values(), key=lambda row: row.id != launch.id)


def lock_order(db, launch: Launch) -> None:
    """Sérialise les dépôts d'une même commande : deux dépôts simultanés du même
    fichier ne peuvent pas se manquer mutuellement (verrou levé à la fin de la transaction)."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": "framatex-duplicates:" + order_key(launch)})


def candidate_ref(version_id: str) -> str:
    return hashlib.sha256(f"framatex-duplicate:{version_id}".encode()).hexdigest()[:32]


def _case_label(db, document: Document) -> str:
    if document.optional_case_id:
        from .models import OptionalDocumentCase
        case = db.get(OptionalDocumentCase, document.optional_case_id)
        if case:
            return case.title
    return document.doc_type


def exact_matches(db, launch: Launch, digest: str, exclude_document_id: str | None = None) -> list[tuple]:
    launches = {item.id: item for item in order_launches(db, launch)}
    query = (select(DocumentVersion, Document, Folder).join(Document, DocumentVersion.document_id == Document.id)
             .join(Folder, Document.folder_id == Folder.id)
             .where(Folder.launch_id.in_(list(launches)), DocumentVersion.sha256 == digest,
                    Document.deleted_at.is_(None), DocumentVersion.deleted_at.is_(None)))
    if exclude_document_id:
        query = query.where(Document.id != exclude_document_id)
    rows = []
    for version, document, folder in db.execute(query):
        current = current_version(document)
        rows.append((launches[folder.launch_id], folder, document, version, current is not None and current.id == version.id))
    return sorted(rows, key=lambda row: (row[0].id != launch.id, row[3].created_at))


def describe(db, user, launch: Launch, match: tuple) -> dict:
    """Présentation d'une correspondance exacte selon les habilitations du lecteur."""
    from .access_control import can, launch_accessible
    other_launch, folder, document, version, is_current = match
    accessible = launch_accessible(db, user, other_launch)
    allowed = lambda action: accessible and can(user, action, folder.slug, launch_id=other_launch.id)
    item = {"kind": "exact_duplicate", "candidate_ref": candidate_ref(version.id),
            "same_launch": other_launch.id == launch.id, "historical": not is_current,
            "_candidate_version_id": version.id, "_candidate_document_id": document.id}
    if allowed("document.read") and allowed("controls.read"):
        item.update(access="full", folder=folder.slug, folder_label=FOLDER_LABELS.get(folder.slug, folder.label),
                    case=_case_label(db, document), title=document.title, doc_type=document.doc_type,
                    original_name=version.original_name, candidate_version=version.number,
                    candidate_document_id=document.id, candidate_version_id=version.id,
                    uploaded_at=version.created_at.isoformat(), launch_id=other_launch.id,
                    launch_name=other_launch.name, can_open=True,
                    can_download=allowed("document.download"))
    elif allowed("document.read"):       # liste du sous-dossier visible, contrôles non accordés
        item.update(access="metadata", folder=folder.slug, folder_label=FOLDER_LABELS.get(folder.slug, folder.label),
                    case=_case_label(db, document), message="Un fichier identique existe déjà dans cette commande. "
                    "Son contenu ne vous est pas accessible ; contactez le responsable habilité pour le consulter.")
    else:
        item.update(access="restricted", message=RESTRICTED_MESSAGE)
    item["evidence"] = ["Empreinte SHA-256 identique : fichier strictement identique, même s'il a été renommé."]
    item["evidence_signature"] = hashlib.sha256(f"exact:{version.id}:{version.sha256}".encode()).hexdigest()
    return item


def public(item: dict) -> dict:
    return {key: value for key, value in item.items() if not key.startswith("_")}


def exact_duplicates(db, user, launch: Launch, digest: str, exclude_document_id: str | None = None) -> list[dict]:
    return [describe(db, user, launch, match) for match in exact_matches(db, launch, digest, exclude_document_id)]
