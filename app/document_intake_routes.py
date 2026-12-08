"""Preview a single transfer and publish the same bytes after confirmation."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .active_documents import active_versions, current_version
from .core import get_current_user, get_db
from .document_intake import ALIASES, deferred_ocr, identification_status, normalized, read_safely
from .document_intake_models import DocumentIdentification, PendingDocumentUpload
from .document_intelligence_models import DocumentRelationshipDecision
from .document_relationships import propose_relationships
from . import blob_backend
from .main import (SLUGS, STORAGE, audit, get_doc, get_launch, must, permitted, persist_document,
                   persist_version, require_active_launch_rule, store_upload)
from .models import Document, DocumentVersion, User
from .upload_limits import limits_mib

router = APIRouter()
EXPIRY = timedelta(hours=2)


class PublishUpload(BaseModel):
    folder: str
    doc_type: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=220)
    comment: str = Field(default='', max_length=2000)
    justification: str = Field(default='', max_length=1800)
    confirm_type: bool = False
    rule_id: str | None = None
    document_id: str | None = None
    relationship_action: str | None = None
    relationship_candidate_version_id: str | None = None
    relationship_reason: str = Field(default='', max_length=1800)
    optional_case_id: str | None = None


class VerifyType(BaseModel):
    justification: str = Field(default='', max_length=1800)


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def clean_expired(db):
    expired = list(db.scalars(delete(PendingDocumentUpload).where(PendingDocumentUpload.expires_at <= now())
                              .returning(PendingDocumentUpload.disk_name)))
    db.commit()
    for name in expired:
        blob_backend.discard(STORAGE, name)


def destination(db, user, launch_id, folder):
    if folder not in SLUGS:
        raise HTTPException(422, 'Sous-dossier invalide')
    for action in ('launch.read', 'document.read', 'document.write'):
        must(user, action, None if action == 'launch.read' else folder)
    entity = next((item for item in get_launch(db, launch_id).folders if item.slug == folder), None)
    if not entity:
        raise HTTPException(404, 'Sous-dossier introuvable')
    return entity


@router.get('/api/workspace/upload-limits')
def upload_limits(user: User = Depends(get_current_user)):
    must(user, 'launch.read')
    return {'mib': limits_mib()}


@router.post('/api/launches/{launch_id}/document-uploads', status_code=201)
async def stage_document(launch_id: str, folder: str = Form(...), file: UploadFile = File(...),
                         user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    destination(db, user, launch_id, folder)
    clean_expired(db)
    # Connexion rendue au pool pendant le transfert et l'analyse (plusieurs secondes avec l'OCR) :
    # sinon une vingtaine de dépôts simultanés épuisent le pool et bloquent toutes les requêtes.
    db.commit()
    original, disk_name, size, sha, mime = await store_upload(file)
    try:
        analysis = await run_in_threadpool(read_safely, STORAGE / disk_name, original, allow_ocr=not deferred_ocr())
        if deferred_ocr() and any(item['code'] == 'ocr_required' for item in analysis['limitations']):
            analysis['warnings'].append("Le texte des scans sera indexé après publication par le service documentaire.")
        launch = get_launch(db, launch_id)
        from .duplicate_scope import public
        analysis['relationships'] = [public(item) for item in propose_relationships(db, user, launch, sha, analysis)]
        from .contextual_verification import assess
        # La prévisualisation est limitée au contexte autorisé de cette commande.
        # Le contrôle est recalculé au moment de publier, avec la case réellement choisie.
        analysis['verification'] = assess(db, user, launch, analysis, folder=folder, doc_type='',
                                          relationships=analysis['relationships'])
        staged = PendingDocumentUpload(launch_id=launch_id, user_id=user.id, folder=folder,
                                        original_name=original, disk_name=disk_name, size=size, sha256=sha,
                                        content_type=mime, analysis=analysis, expires_at=now() + EXPIRY)
        db.add(staged)
        db.commit()
    except BaseException:
        db.rollback()
        blob_backend.discard(STORAGE, disk_name)
        raise
    return {'id': staged.id, 'analysis': public_analysis(user, analysis), 'size': size, 'sha256': sha}


def public_analysis(user, analysis):
    classification = analysis['classification']
    suggestions = [{**item, 'canonical_type': ALIASES.get(normalized(item['doc_type']), item['doc_type'])}
                   for item in classification['suggestions']
                   if permitted(user, 'document.read', item['folder']) and permitted(user, 'document.write', item['folder'])]
    public = {key: value for key, value in analysis.items() if key not in {'comparison_text', 'comparison_lines'}}
    public['relationships'] = [
        {**item, 'can_add_version': item.get('access', 'full') == 'full' and item['kind'] != 'exact_duplicate'
         and permitted(user, 'document.version', item['folder'])}
        for item in analysis.get('relationships', [])
    ]
    decisive = (classification['decisive'] and bool(suggestions)
                and suggestions[0]['doc_type'] == classification['suggestions'][0]['doc_type'])
    if classification['decisive'] and not decisive and not public.get('coherence', {}).get('message'):
        # Le type repéré relève d'un sous-dossier non attribué : l'expliquer plutôt qu'un message générique.
        public['coherence'] = {**public.get('coherence', {}), 'message': (
            "Type à vérifier : le type repéré dans ce fichier relève d'un sous-dossier qui ne vous est pas attribué. "
            "Choisissez la case adaptée ou contactez le responsable de la commande.")}
    return {**public, 'classification': {**classification, 'suggestions': suggestions, 'decisive': decisive}}


def staged_upload(db, user, launch_id, upload_id):
    must(user, 'launch.read')
    staged = db.get(PendingDocumentUpload, upload_id)
    if not staged or staged.user_id != user.id or staged.launch_id != launch_id or staged.expires_at <= now():
        raise HTTPException(404, 'Transfert introuvable ou expiré')
    return staged


def claim(db, staged):
    deleted = db.execute(delete(PendingDocumentUpload).where(PendingDocumentUpload.id == staged.id,
                         PendingDocumentUpload.expires_at > now()))
    if deleted.rowcount != 1:
        raise HTTPException(409, 'Ce transfert a déjà été traité ou a expiré')


@router.delete('/api/launches/{launch_id}/document-uploads/{upload_id}', status_code=204)
def cancel_document(launch_id: str, upload_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    staged = staged_upload(db, user, launch_id, upload_id)
    claim(db, staged)
    db.commit()
    blob_backend.discard(STORAGE, staged.disk_name)
    return Response(status_code=204)


@router.post('/api/launches/{launch_id}/document-uploads/{upload_id}/publish', status_code=201)
def publish_document(launch_id: str, upload_id: str, payload: PublishUpload,
                     user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    staged = staged_upload(db, user, launch_id, upload_id)
    destination(db, user, launch_id, staged.folder)
    entity = destination(db, user, launch_id, payload.folder)
    title, doc_type = payload.title.strip(), payload.doc_type.strip()
    from .optional_documents import OPTIONAL_TYPE, attach
    case = attach(db, user, launch_id, payload.folder, payload.optional_case_id)
    if case:
        if payload.rule_id:
            raise HTTPException(422, 'Une pièce complémentaire ne remplace pas une exigence standard')
        doc_type = OPTIONAL_TYPE                    # jamais une exigence standard sans reclassement explicite
    if not title or not doc_type:
        raise HTTPException(422, 'Titre et type documentaire obligatoires')
    if payload.rule_id:
        _, rule = require_active_launch_rule(db, launch_id, payload.rule_id)
        if (rule.folder_slug, rule.document_type) != (payload.folder, doc_type):
            raise HTTPException(422, 'Le classement doit correspondre à la pièce attendue')
    from .duplicate_scope import lock_order, public
    # Dépôts simultanés d'une même commande traités l'un après l'autre : le second voit le premier.
    lock_order(db, get_launch(db, launch_id))
    proposals = propose_relationships(db, user, get_launch(db, launch_id), staged.sha256, staged.analysis)
    chosen = payload.relationship_candidate_version_id
    selected = next((item for item in proposals if chosen and chosen in
                     {item.get('candidate_version_id'), item.get('candidate_ref')}), None)
    exact = [item for item in proposals if item['kind'] == 'exact_duplicate']
    if proposals and not payload.relationship_action:
        raise HTTPException(409, ('Doublon exact : ce fichier existe déjà dans cette commande. Annulez le dépôt '
                                  'ou justifiez la conservation du doublon.') if exact else
                            'Choisissez comment traiter le rapprochement documentaire proposé')
    if payload.relationship_action not in {None, 'new_version', 'new_document', 'keep_duplicate'}:
        raise HTTPException(422, 'Décision de rapprochement invalide')
    if exact and payload.relationship_action != 'keep_duplicate':
        # Jamais de nouvelle version ni de document « indépendant » pour un fichier strictement identique.
        raise HTTPException(422, 'Fichier strictement identique à une pièce de cette commande : annulez le dépôt '
                                 'ou justifiez la conservation du doublon.')
    if exact and selected not in exact:
        selected = exact[0]
    relationship_reason = payload.relationship_reason.strip()
    if payload.relationship_action in {'new_version', 'keep_duplicate'} and not selected:
        raise HTTPException(422, 'Sélectionnez le document rapproché')
    if payload.relationship_action == 'keep_duplicate' and len(relationship_reason) < 12:
        raise HTTPException(422, 'Justifiez la conservation du doublon en au moins 12 caractères')
    chosen_document_id = payload.document_id
    if payload.relationship_action == 'new_version':
        chosen_document_id = selected['candidate_document_id']
    elif payload.relationship_action in {'new_document', 'keep_duplicate'}:
        # Ne pas rattacher au document proposé : nouvelle version du document explicitement
        # choisi (« Déposer une nouvelle version »), sinon nouveau document.
        chosen_document_id = payload.document_id
    document = db.get(Document, chosen_document_id) if chosen_document_id else None
    if chosen_document_id and (not document or document.folder_id != entity.id or document.doc_type != doc_type):
        raise HTTPException(404, 'Document introuvable pour ce type et ce sous-dossier')
    if document:
        # Déposer une pièce et créer une version sont deux responsabilités
        # distinctes dans la matrice d'habilitations.
        must(user, 'document.version', document.folder.slug)
    if not blob_backend.resolve(STORAGE, staged.disk_name).is_file():
        raise HTTPException(503, 'Fichier temporaire indisponible')
    analysis = dict(staged.analysis)
    from .contextual_verification import assess
    # Le choix final peut différer de la case initiale : ne jamais réutiliser
    # aveuglément un contrôle établi avant que l'utilisateur ait choisi sa case.
    analysis['relationships'] = [public(item) for item in proposals]
    analysis['verification'] = assess(db, user, get_launch(db, launch_id), analysis,
                                      folder=entity.slug, doc_type=doc_type, relationships=proposals)
    status = identification_status(analysis, entity.slug, doc_type)
    justification = payload.justification.strip()
    # The explicit confirmation checkbox, not a free-text motive, records the
    # human classification decision. A reason remains optional in the audit.
    # Le choix d'une case complémentaire est une décision humaine de classement.
    confirmed = (payload.confirm_type or bool(case)) and status in {'to_verify', 'incompatible'}
    identified = {'analysis': analysis, 'status': 'confirmed' if confirmed else status,
                  'justification': justification or None, 'reviewed_by': user.id if confirmed else None}
    stored = (staged.original_name, staged.disk_name, staged.size, staged.sha256, staged.content_type)
    claim(db, staged)
    try:
        result = (persist_version(db, user, stored, document, payload.comment, identified) if document else
                  persist_document(db, user, stored, entity, title, doc_type, payload.comment, identified))
        if case and not document:
            db.get(Document, result['id']).optional_case_id = case.id
            result['optional_case_id'] = case.id
            audit(db, user, 'optional_case.attach', 'document', result['id'], {'case': case.id, 'title': case.title})
        if payload.relationship_action:
            latest_id = result['latest']['id']
            evidence = selected['evidence_signature'] if selected else staged.sha256
            kind = selected['kind'] if selected else 'new_document'
            db.add(DocumentRelationshipDecision(
                launch_id=launch_id, uploaded_version_id=latest_id,
                candidate_version_id=selected['_candidate_version_id'] if selected and '_candidate_version_id' in selected
                else selected['candidate_version_id'] if selected else None,
                evidence_signature=evidence, relationship_kind=kind,
                action=payload.relationship_action, reason=relationship_reason, decided_by=user.id))
            audit(db, user, 'document.relationship.decide', 'document_version', latest_id,
                  {'kind': kind, 'action': payload.relationship_action,
                   'candidate_version_id': (selected.get('_candidate_version_id') or selected.get('candidate_version_id'))
                   if selected else None})
        audit(db, user, 'intake.classification.publish', 'document_version', result['latest']['id'],
              {'status': identified['status'], 'justification': justification,
               'contextual_status': analysis['verification']['status'],
               'contextual_findings': [item['code'] for item in analysis['verification']['findings']]})
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, 'Conflit de dépôt ou de version. Réessayez.') from exc
    return {**result, 'identification': identified['status']}


@router.post('/api/document-versions/{version_id}/identification/confirm')
def verify_type(version_id: str, payload: VerifyType, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    version = db.get(DocumentVersion, version_id)
    if not version:
        raise HTTPException(404, 'Version introuvable')
    document = get_doc(db, version.document_id)
    must(user, 'launch.read')
    must(user, 'document.read', document.folder.slug)
    must(user, 'quality.review', document.folder.slug)
    if version is not current_version(document):
        raise HTTPException(409, 'Vérifiez la version courante du document')
    item = db.get(DocumentIdentification, version_id)
    if not item or item.status not in {'to_verify', 'incompatible'}:
        raise HTTPException(409, 'Aucune vérification de type en attente pour cette version')
    justification = payload.justification.strip()
    item.status, item.justification, item.reviewed_by = 'confirmed', justification, user.id
    audit(db, user, 'intake.classification.confirm', 'document_version', version_id, {'justification': justification})
    db.commit()
    return {'status': item.status}
