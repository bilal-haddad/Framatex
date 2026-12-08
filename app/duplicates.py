"""Doublons : un même contenu (SHA-256) dans plusieurs documents d'une même commande (Dossier Jaune).

Seules les versions courantes des sous-dossiers lisibles par l'utilisateur sont
comparées : un document identique placé dans un sous-dossier non autorisé n'est
jamais révélé. Un doublon examiné et conservé (motif obligatoire) n'est plus
signalé, tant qu'aucune nouvelle pièce identique ne s'ajoute au groupe.
"""
from __future__ import annotations

import json
from collections import defaultdict

from sqlalchemy import select

from .active_documents import current_version
from .completeness_models import DuplicateReview
from .models import User


def duplicate_groups(db, user, launch):
    """Périmètre : le Dossier Jaune de la commande (lancements de même référence), jamais
    une commande indépendante. Un groupe n'est listé que s'il touche ce lancement."""
    from .access_control import can, launch_accessible
    from .duplicate_scope import order_launches
    by_digest = defaultdict(list)
    from sqlalchemy.orm import selectinload
    from .models import Document
    launches = order_launches(db, launch)
    folders = [folder for item in launches for folder in item.folders]
    documents = defaultdict(list)
    for document in db.scalars(select(Document).options(selectinload(Document.versions)).where(
            Document.folder_id.in_([f.id for f in folders]), Document.deleted_at.is_(None))):
        documents[document.folder_id].append(document)
    for item in launches:
        if not launch_accessible(db, user, item):
            continue
        for folder in item.folders:
            if not (can(user, "document.read", folder.slug, launch_id=item.id)
                    and can(user, "controls.read", folder.slug, launch_id=item.id)):
                continue
            for document in documents.get(folder.id, []):
                current = current_version(document)      # documents et versions supprimés exclus
                if current is not None:
                    by_digest[current.sha256].append((folder.slug, document, current, item))
    reviews = {}
    for review in db.scalars(select(DuplicateReview).where(DuplicateReview.launch_id == launch.id)
                             .order_by(DuplicateReview.decided_at)):
        reviews[review.sha256] = review          # la dernière décision fait foi
    groups = []
    for digest, items in by_digest.items():
        if len(items) < 2 or not any(other.id == launch.id for *_, other in items):
            continue
        review = reviews.get(digest)
        reviewed = bool(review and {v.id for _, _, v, _ in items} <= set(json.loads(review.version_ids)))
        author = db.get(User, review.decided_by) if reviewed else None
        groups.append({
            "sha256": digest, "reviewed": reviewed,
            "review": {"reason": review.reason, "by": author.name if author else None,
                       "at": review.decided_at.isoformat()} if reviewed else None,
            "documents": [{"document_id": d.id, "title": d.title, "doc_type": d.doc_type, "folder": slug,
                           "version": v.number, "version_id": v.id, "original_name": v.original_name,
                           "created_at": v.created_at.isoformat(), "launch_id": other.id,
                           "launch_name": other.name, "same_launch": other.id == launch.id}
                          for slug, d, v, other in sorted(items, key=lambda item: item[2].created_at)],
        })
    return sorted(groups, key=lambda g: g["documents"][-1]["created_at"], reverse=True)
