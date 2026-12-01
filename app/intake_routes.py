"""0.5 : aperçu OCR et classement, vérification humaine avant dépôt/exploitation."""
from __future__ import annotations
import json
from difflib import SequenceMatcher
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from . import blob_backend
from .active_documents import active_versions, current_version
from .core import get_db, get_current_user
from .models import DocumentVersion, Document, User
from .intake_models import ConfirmedField
from .intake import PATTERNS
from .document_index_models import DocumentIndexJob
from .document_intake import deferred_ocr, read_safely
from .document_intake_models import DocumentIdentification
from . import assistant_gemini
from .main import STORAGE, SLUGS, audit, get_doc, get_launch, must, permitted, store_upload

router=APIRouter()

class ConfirmField(BaseModel):
    field_key: str
    value: str = Field(min_length=1,max_length=140)
    unit: str = Field(default="",max_length=30)
    source_excerpt: str = Field(default="",max_length=180)


class GeminiDocumentRequest(BaseModel):
    # L'utilisateur doit confirmer explicitement la transmission du document.
    allow_transmission: bool = False

@router.post('/api/launches/{launch_id}/intake/preview')
async def intake_preview(launch_id:str,file:UploadFile=File(...),user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    must(user,'launch.read')
    get_launch(db,launch_id)
    # On n'effectue aucune analyse si le collaborateur n'a le droit de déposer dans aucune rubrique.
    if not any(permitted(user,'document.write',f) for f in SLUGS):
        raise HTTPException(403,'Dépôt interdit')
    name, disk_name, *_ = await store_upload(file)
    path = STORAGE / disk_name
    try:
        result = await run_in_threadpool(read_safely, path, name)
        result.pop('comparison_text', None)
        result.pop('comparison_lines', None)
        original = result['classification']['suggestions']
        # Ne jamais révéler une rubrique suggérée que le collaborateur n'a pas le droit d'utiliser.
        filtered = [x for x in original if permitted(user, 'document.write', x['folder'])]
        result['classification']['suggestions'] = filtered
        result['classification']['decisive'] = bool(filtered) and original[0] == filtered[0] and result['classification']['decisive']
        return result
    finally:
        blob_backend.discard(STORAGE, disk_name)

@router.get('/api/document-versions/{version_id}/intake')
def version_intake(version_id:str,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    v=db.get(DocumentVersion,version_id)
    if not v or v.deleted_at is not None or v.document.deleted_at is not None:raise HTTPException(404,'Version introuvable')
    doc=get_doc(db,v.document_id)
    must(user,'launch.read')
    must(user,'document.read',doc.folder.slug)
    # L'analyse indexée complète le relevé humain sans modifier la décision de classement.
    identification = db.get(DocumentIdentification, v.id)
    job = db.get(DocumentIndexJob, v.id) if db.get_bind().dialect.name == "postgresql" else None
    if job and job.analysis:
        result = dict(job.analysis)
    elif identification and identification.analysis['method'] not in {'busy', 'analysis_failed', 'ocr_unavailable', 'pdf_unreadable'}:
        result = dict(identification.analysis)
    else:
        path = blob_backend.resolve(STORAGE, v.disk_name)
        if not path.exists():
            raise HTTPException(503, 'Fichier indisponible')
        result = read_safely(path, v.original_name, allow_ocr=not deferred_ocr())
    # Le worker d'indexation peut avoir une copie antérieure de l'analyse. Les
    # enrichissements manuels (Gemini) de la version restent prioritaires.
    if identification and identification.analysis:
        for key in ('gemini', 'verification'):
            if key in identification.analysis:
                result[key] = identification.analysis[key]
    if job:
        result['indexing_status'] = job.status
        if deferred_ocr() and job.status in {'pending', 'processing'}:
            result['warnings'] = [*result['warnings'], 'Indexation du contenu en cours.']
    result.pop('comparison_text', None)
    result.pop('comparison_lines', None)
    result['identification'] = {'status': identification.status, 'justification': identification.justification} if identification else None
    result['version_id']=v.id
    # Stable, access-checked envelope for a future local consumer.  It is
    # assembled from the authorised relational context, never inferred from OCR.
    result['document_context'] = {
        'document_id': doc.id,
        'document_version_id': v.id,
        'version_number': v.number,
        'launch_id': doc.folder.launch_id,
        'order_reference': doc.folder.launch.order_ref,
        'folder': doc.folder.slug,
    }
    # The registered hash is authoritative for a stored version.
    result['sha256'] = v.sha256
    # Configuration uniquement : aucun secret ni contenu n'est révélé au navigateur.
    result['gemini_document_available'] = assistant_gemini.document_enabled()
    candidates = {item['key']: item for item in result.get('fields', [])}
    result['confirmed']=[{
        'key':x.field_key,'value':x.value,'unit':x.unit,'source_excerpt':x.source_excerpt,
        'method':candidates.get(x.field_key, {}).get('method'),
        'page':candidates.get(x.field_key, {}).get('page'),
        'sheet':candidates.get(x.field_key, {}).get('sheet'),
        'cell':candidates.get(x.field_key, {}).get('cell'),
        'status':'confirmed','confirmed_at':x.confirmed_at.isoformat()
    } for x in db.scalars(select(ConfirmedField).where(ConfirmedField.document_version_id==v.id)).all()]
    return result


@router.post('/api/document-versions/{version_id}/intake/gemini')
async def gemini_document_review(version_id: str, payload: GeminiDocumentRequest,
                                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Demande manuelle d'une seconde lecture multimodale, jamais automatique."""
    v = db.get(DocumentVersion, version_id)
    if not v or v.deleted_at is not None or v.document.deleted_at is not None:
        raise HTTPException(404, 'Version introuvable')
    doc = get_doc(db, v.document_id)
    must(user, 'launch.read'); must(user, 'document.read', doc.folder.slug); must(user, 'controls.read', doc.folder.slug)
    if not payload.allow_transmission:
        raise HTTPException(400, 'Confirmez explicitement la transmission autorisée du document')
    if not assistant_gemini.document_enabled():
        raise HTTPException(503, 'Analyse Gemini documentaire non configurée ou transmission non autorisée')
    identification = db.get(DocumentIdentification, v.id)
    if not identification:
        raise HTTPException(409, 'Analyse locale indisponible pour cette version')
    path = blob_backend.resolve(STORAGE, v.disk_name)
    if not path.is_file() or path.stat().st_size > 6 * 1024 * 1024:
        raise HTTPException(413, 'Document trop volumineux pour une analyse multimodale')
    # Copie superficielle : SQLAlchemy doit voir une nouvelle valeur JSON pour
    # persister l'enrichissement, même si l'analyse précédente est un dict mutable.
    local = dict(identification.analysis or {})
    context = {
        'document_type_selected': doc.doc_type, 'folder_selected': doc.folder.slug,
        'order_reference': doc.folder.launch.order_ref, 'document_version': v.number,
        'classification': [{key: item.get(key) for key in ('doc_type', 'folder', 'confidence', 'reason', 'evidence')}
                           for item in (local.get('classification', {}).get('suggestions') or [])[:3]],
        'fields': [{key: item.get(key) for key in ('key', 'value', 'original_value', 'unit', 'page', 'sheet', 'cell', 'source_excerpt', 'confidence')}
                   for item in local.get('fields', [])[:30]],
        'sources': [{key: item.get(key) for key in ('method', 'page', 'sheet', 'cell', 'paragraph', 'table', 'row')}
                    for item in local.get('sources', [])[:80]],
        'text_excerpt': (local.get('extracted_text') or local.get('text_excerpt') or '')[:8000],
    }
    try:
        review = await run_in_threadpool(assistant_gemini.analyze_document, context, path.read_bytes(), v.content_type)
    except assistant_gemini.GeminiUnavailable:
        raise HTTPException(503, 'Analyse Gemini indisponible ; les contrôles locaux restent inchangés')
    from .contextual_verification import merge_gemini
    local['verification'] = merge_gemini(local.get('verification') or {}, review)
    local['gemini'] = review.model_dump(mode='json')
    identification.analysis = local
    audit(db, user, 'document.gemini.review', 'document_version', v.id,
          {'version': v.number, 'provider': 'gemini_multimodal', 'human_confirmation_required': True})
    db.commit()
    return {'verification': local['verification'], 'gemini': local['gemini'], 'version_id': v.id,
            'notice': 'Avis multimodal enregistré ; aucune décision documentaire n’a été appliquée.'}


@router.get('/api/document-versions/{version_id}/compare-previous')
def compare_previous(version_id: str, user: User=Depends(get_current_user), db: Session=Depends(get_db)):
    """Compare une version uniquement à sa précédente version du même document."""
    current=db.get(DocumentVersion,version_id)
    if not current: raise HTTPException(404,'Version introuvable')
    document=get_doc(db,current.document_id)
    must(user,'launch.read');must(user,'document.read',document.folder.slug)
    must(user,'controls.read',document.folder.slug)
    previous=next((item for item in document.versions if item.number==current.number-1),None)
    if not previous: return {'status':'first_version','current_version':current.number,'changes':[],'notice':'Première version : aucune comparaison disponible.'}
    before=db.get(DocumentIdentification,previous.id);after=db.get(DocumentIdentification,current.id)
    def field_map(item, version):
        values = {entry['key']:{**entry, 'verification_status':'proposed'}
                  for entry in item.analysis.get('fields',[])} if item else {}
        for confirmed in db.scalars(select(ConfirmedField).where(
                ConfirmedField.document_version_id == version.id)).all():
            source = values.get(confirmed.field_key, {})
            values[confirmed.field_key] = {**source, 'key':confirmed.field_key,
                'value':confirmed.value, 'unit':confirmed.unit,
                'source_excerpt':confirmed.source_excerpt,
                'verification_status':'confirmed'}
        return values
    old,new=field_map(before,previous),field_map(after,current)
    changes=[]
    for key in sorted(set(old)|set(new)):
        a,b=old.get(key),new.get(key)
        av=(a.get('value'),a.get('unit')) if a else None
        bv=(b.get('value'),b.get('unit')) if b else None
        if av!=bv:
            changes.append({'field':key,'kind':'added' if a is None else 'removed' if b is None else 'changed',
                'previous':a,'current':b,'explanation':'Valeur extraite automatiquement; confirmer avec le document source.'})
    from .quality_models import ExcelInspection
    inspection=db.scalar(select(ExcelInspection).where(ExcelInspection.document_version_id==current.id))
    formulas=[]
    if inspection:
        formulas=[item for item in json.loads(inspection.findings_json) if item.get('type') in {'formula_changed','formula_removed','broken_reference'}]
    old_lines=(before.analysis.get('comparison_lines') if before else None) or ((before.analysis.get('text_excerpt','').splitlines()) if before else [])
    new_lines=(after.analysis.get('comparison_lines') if after else None) or ((after.analysis.get('text_excerpt','').splitlines()) if after else [])
    matcher=SequenceMatcher(None,old_lines,new_lines,autojunk=False)
    text_changes=[]
    for tag,i1,i2,j1,j2 in matcher.get_opcodes():
        if tag=='equal':continue
        if tag in {'delete','replace'}:
            text_changes.extend({'kind':'removed','text':line[:500]} for line in old_lines[i1:i2] if len(line.strip())>=4)
        if tag in {'insert','replace'}:
            text_changes.extend({'kind':'added','text':line[:500]} for line in new_lines[j1:j2] if len(line.strip())>=4)
        if len(text_changes)>=30:break
    from .quality_models import CrossDocumentRule
    from .workflow_models import ImpactRule
    controls=[]
    for rule in db.scalars(select(CrossDocumentRule).where(CrossDocumentRule.active.is_(True))).all():
        if ((rule.left_folder,rule.left_doc_type)==(document.folder.slug,document.doc_type) or
                (rule.right_folder,rule.right_doc_type)==(document.folder.slug,document.doc_type)):
            if all(permitted(user, action, folder)
                   for folder in (rule.left_folder, rule.right_folder)
                   for action in ('document.read', 'controls.read')):
                controls.append({'kind':'coherence','id':rule.id,'name':rule.name})
    for rule in db.scalars(select(ImpactRule).where(ImpactRule.active.is_(True),
            ImpactRule.source_kind=='document',ImpactRule.source_key==document.doc_type,
            ImpactRule.source_folder==document.folder.slug)).all():
        if all(permitted(user, action, folder)
               for folder in (document.folder.slug, rule.target_folder)
               for action in ('document.read', 'controls.read')):
            controls.append({'kind':'impact','id':rule.id,'name':rule.name})
    return {'status':'compared','document_id':document.id,'previous_version':previous.number,
        'current_version':current.number,'changes':changes,'excel_formula_changes':formulas,
        'text_changes':text_changes[:30],'controls_to_recheck':controls,
        'notice':'Comparaison indicative : les valeurs confirmées sont distinguées des propositions; les textes et formules restent à vérifier dans les sources.'}

@router.post('/api/document-versions/{version_id}/intake/confirm',status_code=201)
def confirm_field(version_id:str,payload:ConfirmField,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    v=db.get(DocumentVersion,version_id)
    if not v:raise HTTPException(404,'Version introuvable')
    doc=get_doc(db,v.document_id)
    must(user,'launch.read')
    must(user,'document.read',doc.folder.slug)
    must(user,'value.write',doc.folder.slug)
    if payload.field_key not in PATTERNS:raise HTTPException(422,'Champ métier inconnu')
    if v is not current_version(doc):raise HTTPException(409,'Une nouvelle version du document existe')
    item=ConfirmedField(document_version_id=v.id,field_key=payload.field_key,
          value=payload.value.strip(),unit=payload.unit.strip(),source_excerpt=payload.source_excerpt.strip(),confirmed_by=user.id)
    db.add(item)
    try:
        db.flush()
        audit(db,user,'intake.field.confirm','document_version',v.id,{'key':payload.field_key})
        db.commit()
    except IntegrityError:
        db.rollback();raise HTTPException(409,'Ce champ a déjà été confirmé pour cette version')
    return {'id':item.id,'key':item.field_key,'value':item.value,'unit':item.unit,'version_id':v.id}
