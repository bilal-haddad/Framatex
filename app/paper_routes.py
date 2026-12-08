"""0.6 — Liaison papier par QR et passeport numérique de chaque version.

Le QR est un simple pointeur vers un lancement. Il ne transporte aucun secret ni
aucun droit d'accès. Le passeport expose le hash archivé ET une vérification
indépendante des octets actuellement stockés.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import textwrap
from datetime import datetime, timezone
from html import escape
from urllib.parse import urlsplit

import qrcode
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .core import get_current_user, get_db
from .models import DocumentVersion, User
from .internal_models import AutonomousOrderPassport
from .workflow_models import DocumentReview

logger = logging.getLogger("framatex.paper")
router = APIRouter(tags=["0.6 — Papier et passeport"])


def _context():
    # Avoid a circular import when main.py includes this router.
    from .main import STORAGE, audit, get_launch, is_admin, must, permitted
    return STORAGE, audit, get_launch, is_admin, must, permitted


def _public_base_url() -> str:
    """Never trust Host or X-Forwarded-* when creating scannable labels."""
    value = os.getenv("FRAMATEX_PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.path not in {"", "/"}):
        logger.error("FRAMATEX_PUBLIC_BASE_URL invalide : origine HTTP(S) sans chemin attendue")
        raise HTTPException(503, "Le QR code est momentanément indisponible.")
    return value


def _origin_scope(base: str) -> str:
    """« local » si l'origine encodée n'est joignable que depuis le serveur lui-même."""
    host = (urlsplit(base).hostname or "").lower()
    if host in {"localhost", "::1"} or host.startswith("127.") or host == "0.0.0.0":
        return "local"
    return "network"


def _qr_png(value: str) -> bytes:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=4)
    qr.add_data(value)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


AUTONOMOUS_FIELDS = {
    "order_ref": ("N° commande FRAMATEX", False), "client_name": ("Client", False),
    "orli_ref": ("Référence ORLI", False), "name": ("Projet", False),
    "article": ("Article / modèle", False), "description": ("Désignation", False),
    "color": ("Couleur", False), "quantity": ("Quantité commandée", False),
    "quantity_launched": ("Quantité lancée", False), "quantity_delivered": ("Quantité livrée", False),
    "desired_date": ("Date souhaitée", False), "workshop": ("Atelier", False),
    "of_number": ("N° OF", False), "client_order_ref": ("Référence commande client", False),
    "status": ("Statut", False),
}
QR_TEXT_LIMIT = 1100  # version/capacité prudente pour une impression lisible (ECC M).


class AutonomousPassportRequest(BaseModel):
    fields: list[str] = Field(min_length=1, max_length=15)


def _autonomous_data(db, launch):
    from .internal_models import LaunchOperations
    ops = db.get(LaunchOperations, launch.id)
    values = {"order_ref": launch.order_ref, "client_name": launch.client_name,
              "orli_ref": launch.orli_ref, "name": launch.name}
    for key in ("article", "description", "color", "quantity", "quantity_launched", "quantity_delivered",
                "desired_date", "workshop", "of_number", "client_order_ref"):
        val = getattr(ops, key, None) if ops else None
        values[key] = val.isoformat() if hasattr(val, "isoformat") else val
    # Financial fields and account personal data are deliberately omitted.
    values["status"] = launch.status
    return values


def _passport_fingerprint(values):
    canonical = json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _passport_text(values, selected, generated_at, revision):
    lines = ["FRAMATEX | PASSEPORT COMMANDE", f"Généré : {generated_at}", f"Version des données : {revision}"]
    for key in selected:
        label, _ = AUTONOMOUS_FIELDS[key]
        value = values.get(key)
        if value is not None and str(value).strip():
            lines.append(f"{label} : {value}")
    payload = "\n".join(lines)
    if len(payload.encode("utf-8")) > QR_TEXT_LIMIT:
        raise HTTPException(413, f"Passeport trop volumineux ({len(payload.encode('utf-8'))} octets). Désélectionnez des champs; aucune donnée n'a été tronquée.")
    return payload


def _passport_pdf(payload: str, title: str, qr_png: bytes) -> bytes:
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfgen import canvas
    except ImportError as exc:
        raise HTTPException(503, "Génération PDF indisponible : installez les dépendances de l’application.") from exc
    output = io.BytesIO()
    page = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    page.setTitle(f"Passeport commande {title}")
    page.setFont("Helvetica-Bold", 17); page.drawString(48, height-56, "FRAMATEX · PASSEPORT COMMANDE")
    page.setFont("Helvetica", 10)
    y = height - 92
    for line in payload.splitlines():
        for wrapped in textwrap.wrap(line, width=82) or [""]:
            if y < 120:
                page.showPage(); page.setFont("Helvetica", 10); y = height - 56
            page.drawString(48, y, wrapped); y -= 17
    page.drawImage(ImageReader(io.BytesIO(qr_png)), width-190, 48, width=135, height=135, preserveAspectRatio=True)
    page.setFont("Helvetica-Oblique", 8); page.drawString(48, 48, "QR autonome : contenu textuel embarqué, lecture hors connexion.")
    page.save()
    return output.getvalue()


def _autonomous(launch_id, fields, user, db):
    _, _, get_launch, _, must, _ = _context()
    must(user, "launch.read"); must(user, "launch.update")
    from .access import must_access
    launch = get_launch(db, launch_id); must_access(db, user, launch_id)
    values = _autonomous_data(db, launch)
    fingerprint = _passport_fingerprint(values)
    selected = list(dict.fromkeys(fields))
    if any(key not in AUTONOMOUS_FIELDS for key in selected):
        raise HTTPException(422, "Champ non autorisé dans le passeport")
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    revision = fingerprint[:12]
    payload = _passport_text(values, selected, generated_at, revision)
    if len(payload.encode("utf-8")) > QR_TEXT_LIMIT:
        raise HTTPException(413, "QR trop dense pour une impression lisible; réduisez les champs sélectionnés.")
    image = _qr_png(payload)
    saved = db.get(AutonomousOrderPassport, launch_id)
    if saved is None:
        saved = AutonomousOrderPassport(launch_id=launch_id, fields_json=json.dumps(selected), payload=payload,
                    png=image, data_fingerprint=fingerprint, generated_at=datetime.now(timezone.utc), generated_by=user.id)
        db.add(saved)
    else:
        saved.fields_json = json.dumps(selected)
        saved.payload = payload
        saved.png = image
        saved.data_fingerprint = fingerprint
        saved.generated_at = datetime.now(timezone.utc)
        saved.generated_by = user.id
    db.commit()
    return payload, image, launch.order_ref or launch.name


def _saved_passport(launch_id, user, db):
    _, _, get_launch, _, must, _ = _context()
    must(user, "launch.read")
    from .access import must_access
    launch = get_launch(db, launch_id)
    must_access(db, user, launch_id)
    saved = db.get(AutonomousOrderPassport, launch_id)
    if saved is None:
        return launch, None, False
    stale = _passport_fingerprint(_autonomous_data(db, launch)) != saved.data_fingerprint
    return launch, saved, stale


@router.get("/api/launches/{launch_id}/autonomous-passport/options")
def autonomous_options(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, _, get_launch, _, must, permitted = _context(); must(user, "launch.read")
    from .access import must_access
    launch = get_launch(db, launch_id); must_access(db, user, launch_id)
    values = _autonomous_data(db, launch)
    saved = db.get(AutonomousOrderPassport, launch_id)
    return {"fields": [{"key": key, "label": label, "value": values.get(key), "available": values.get(key) is not None,
                        "default": key in {"order_ref", "client_name", "orli_ref", "name", "article", "description", "quantity", "desired_date", "status"}}
                       for key, (label, _) in AUTONOMOUS_FIELDS.items()],
            "revision": launch.updated_at.isoformat(),
            "saved_fields": json.loads(saved.fields_json) if saved else None,
            "can_generate": permitted(user, "launch.update"),
            "notice": "Exclut les prix, coordonnées personnelles, secrets et documents. Vérifiez la sélection avant génération."}


@router.get("/api/launches/{launch_id}/autonomous-passport/saved")
def autonomous_saved(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, _, _, _, _, permitted = _context()
    launch, saved, stale = _saved_passport(launch_id, user, db)
    if saved is None:
        return {"saved": False, "launch_id": launch_id,
                "can_generate": permitted(user, "launch.update")}
    return {"saved": True, "launch_id": launch_id, "fields": json.loads(saved.fields_json),
            "payload": saved.payload, "generated_at": saved.generated_at.isoformat(),
            "fingerprint": saved.data_fingerprint, "stale": stale,
            "can_generate": permitted(user, "launch.update"),
            "png_url": f"/api/launches/{launch_id}/autonomous-passport/saved.png",
            "pdf_url": f"/api/launches/{launch_id}/autonomous-passport/saved.pdf"}


@router.get("/api/launches/{launch_id}/autonomous-passport/saved.png")
def autonomous_saved_png(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, saved, _ = _saved_passport(launch_id, user, db)
    if saved is None:
        raise HTTPException(404, "Aucun QR autonome n’a été enregistré pour cette commande")
    return Response(saved.png, media_type="image/png", headers={"Cache-Control": "private, no-store",
                    "X-Content-Type-Options": "nosniff"})


@router.get("/api/launches/{launch_id}/autonomous-passport/saved.pdf")
def autonomous_saved_pdf(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    launch, saved, _ = _saved_passport(launch_id, user, db)
    if saved is None:
        raise HTTPException(404, "Aucun QR autonome n’a été enregistré pour cette commande")
    data = _passport_pdf(saved.payload, launch.order_ref or launch.name, saved.png)
    return Response(data, media_type="application/pdf", headers={"Cache-Control": "private, no-store",
                    "Content-Disposition": 'attachment; filename="passeport-commande.pdf"'})


@router.post("/api/launches/{launch_id}/autonomous-passport/qr.png")
def autonomous_qr(launch_id: str, payload: AutonomousPassportRequest,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    text_value, image, _ = _autonomous(launch_id, payload.fields, user, db)
    return Response(image, media_type="image/png", headers={"Cache-Control": "private, no-store",
                    "X-Framatex-Payload-Bytes": str(len(text_value.encode('utf-8'))), "X-Content-Type-Options": "nosniff"})


@router.post("/api/launches/{launch_id}/autonomous-passport.pdf")
def autonomous_pdf(launch_id: str, payload: AutonomousPassportRequest,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    text_value, image, title = _autonomous(launch_id, payload.fields, user, db)
    data = _passport_pdf(text_value, title, image)
    return Response(data, media_type="application/pdf", headers={"Cache-Control": "private, no-store",
                    "Content-Disposition": f'attachment; filename="passeport-commande.pdf"'})


@router.get("/api/launches/{launch_id}/paper-link")
def paper_link(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, _, get_launch, _, must, _ = _context()
    must(user, "launch.read")
    launch = get_launch(db, launch_id)
    from .access import must_access
    must_access(db, user, launch_id)
    from .internal_models import LaunchOperations
    operations = db.get(LaunchOperations, launch_id)
    base = _public_base_url()
    scope = _origin_scope(base)
    if scope == "local":
        # Détail technique réservé au journal du serveur (jamais affiché) : voir docs/MOBILE_ACCESS.md.
        logger.warning("QR non utilisable sur téléphone : l'adresse publique est celle du poste (%s). "
                       "Démarrer l'accès réseau (scripts/start_network_windows.cmd).", base)
    return {
        "launch_id": launch.id,
        "launch_name": launch.name,
        "order_ref": launch.order_ref,
        "client_name": launch.client_name,
        "article": operations.article if operations else None,
        # UUID only: the QR is stable but remains useless without an authenticated
        # session and the normal per-launch/folder authorization checks.
        "url": f"{base}/espace-framatex#/passport/{launch.id}",
        "origin": base,
        # « local » : l'adresse ne fonctionne que sur le poste qui héberge FRAMATEX (127.0.0.1/localhost).
        "scope": scope,
        "mobile_ready": scope == "network",
        "requires_authentication": True,
        "is_access_token": False,
        "notice": "Le QR code ne donne aucun droit : connexion et habilitations restent obligatoires.",
    }


@router.get("/api/launches/{launch_id}/order-passport")
def order_passport(launch_id: str, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Fresh, permission-filtered mobile identity card for one Dossier Jaune."""
    _, audit, get_launch, _, must, permitted = _context()
    must(user, "launch.read")
    from .access import must_access, visible
    from .internal_models import BusinessPartner, LaunchOperations, LaunchPartner
    from .internal_service import launch_summary
    from .order_sheet import sheet_out
    launch = get_launch(db, launch_id)
    must_access(db, user, launch_id)
    summary = launch_summary(db, user, launch)
    sheet = sheet_out(db, user, launch)
    ops = db.get(LaunchOperations, launch.id)
    partners = []
    if ops:
        partners = [{"type": partner.party_type, "name": partner.name, "reference": partner.business_reference}
                    for partner in db.scalars(select(BusinessPartner).join(LaunchPartner).where(
                        LaunchPartner.launch_id == launch.id).order_by(BusinessPartner.party_type, BusinessPartner.name))]
    folders = []
    missing, pending, alerts = [], [], []
    for folder in summary["folders"]:
        item = {key: folder.get(key) for key in ("slug", "label", "can_read", "documents", "completion", "pending_validation", "alerts")}
        folders.append(item)
        if not folder.get("can_read"):
            continue
        for requirement in folder.get("requirements", []):
            target = {"folder": folder["label"], "title": requirement["title"], "document_type": requirement["document_type"]}
            if requirement["status"] == "missing": missing.append(target)
            if requirement["status"] == "pending_validation": pending.append(target)
        if folder.get("alerts"):
            alerts.append({"folder": folder["label"], "count": folder["alerts"]})
    # Related launches are only a convenience view; filter each with the same
    # central access decision to avoid turning a shared order reference into a leak.
    related = []
    if launch.order_ref:
        from .models import Launch
        related = [{"id": item.id, "name": item.name, "status": item.status, "orli_ref": item.orli_ref}
                   for item in visible(db, user, db.scalars(select(Launch).where(
                       Launch.order_ref == launch.order_ref, Launch.id != launch.id)).all())]
    response.headers["Cache-Control"] = "no-store"
    audit(db, user, "launch.order_passport.read", "launch", launch.id, {"mobile": True})
    db.commit()
    return {"launch_id": launch.id, "sheet": sheet, "partners": partners, "folders": folders,
            "completion": summary["completion"], "missing_documents": missing,
            "pending_validation": pending, "alerts": alerts,
            "inconsistencies": [{"name": row.get("name"), "status": row.get("status")}
                                for row in summary.get("inconsistencies", [])],
            "related_launches": related, "last_modified": summary.get("last_activity"),
            "full_folder_url": f"#/launch/{launch.id}",
            "notice": "Données actualisées depuis FRAMATEX. Le QR ne confère aucun droit d'accès."}


@router.get("/api/launches/{launch_id}/paper-qr.png")
def paper_qr(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = paper_link(launch_id, user, db)
    return Response(content=_qr_png(data["url"]), media_type="image/png",
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/api/launches/{launch_id}/paper-label", response_class=HTMLResponse)
def paper_label(launch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = paper_link(launch_id, user, db)
    ref = escape(data["order_ref"] or data["launch_name"])
    details = " · ".join(escape(v) for v in (data.get("client_name"), data.get("article")) if v)
    if data["mobile_ready"]:
        b64 = base64.b64encode(_qr_png(data["url"])).decode("ascii")
        body = (f'<img alt="QR code de la commande {ref}" src="data:image/png;base64,{b64}">'
                '<p class="note">Scannez ce code pour ouvrir le passeport numérique de la commande.</p>'
                '<p class="note">Connexion requise. Accès réservé aux personnes habilitées.</p>'
                '<div class="controls"><button onclick="window.print()">Imprimer l’étiquette</button></div>')
    else:
        body = ('<p class="note unavailable">QR code indisponible sur téléphone : l’accès mobile n’est pas activé '
                'sur ce poste. Contactez l’administrateur de FRAMATEX avant d’imprimer cette étiquette.</p>')
    name = escape(data["launch_name"]) if data["order_ref"] else ""
    html = f'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Étiquette · {ref}</title>
<style>body{{font:16px Arial,sans-serif;color:#202d27;max-width:550px;margin:60px auto}}
.label{{border:2px solid #26392c;border-radius:14px;padding:32px;text-align:center}}
h1{{font-size:18px;letter-spacing:.06em}}h2{{font-size:26px;margin:8px 0}}h3{{font-size:16px;font-weight:normal;margin:4px 0}}
img{{width:260px;height:260px}}p.note{{font-size:13px;color:#3d4c44}}p.unavailable{{color:#8a4b06;font-weight:bold}}
.controls{{margin-top:18px}}@media print{{body{{margin:0}}.controls{{display:none}}}}</style></head><body>
<div class="label"><h1>FRAMATEX · DOSSIER JAUNE</h1><h2>{ref}</h2>{f"<h3>{name}</h3>" if name else ""}{f"<h3>{details}</h3>" if details else ""}
{body}</div></body></html>'''
    return HTMLResponse(html, headers={"Cache-Control": "private, no-store", "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'", "X-Content-Type-Options": "nosniff"})


def _verify_file(version: DocumentVersion):
    from .main import STORAGE
    path = STORAGE / version.disk_name
    if not path.is_file():
        return {"status": "missing", "actual_sha256": None, "actual_size": None}
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("rb") as handle:
            while block := handle.read(1024 * 1024):
                digest.update(block)
                size += len(block)
    except OSError:
        return {"status": "unavailable", "actual_sha256": None, "actual_size": None}
    actual = digest.hexdigest()
    intact = actual == version.sha256 and size == version.size
    return {"status": "intact" if intact else "mismatch", "actual_sha256": actual, "actual_size": size}


@router.get("/api/document-versions/{version_id}/passport")
def document_passport(version_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, _, _, _, must, _ = _context()
    version = db.get(DocumentVersion, version_id)
    if not version or version.deleted_at is not None or version.document.deleted_at is not None:
        raise HTTPException(404, "Version introuvable")
    document = version.document
    must(user, "launch.read")
    must(user, "document.read", document.folder.slug)
    reviews = db.scalars(select(DocumentReview).where(DocumentReview.document_version_id == version.id)
                         .order_by(DocumentReview.reviewed_at, DocumentReview.id)).all()
    history = sorted(document.versions, key=lambda v: v.number)
    previous = next((v for v in history if v.number == version.number - 1), None)
    uploader = db.get(User, version.uploaded_by)
    return {
        "version_id": version.id,
        "document_id": document.id,
        "title": document.title,
        "document_type": document.doc_type,
        "folder": document.folder.slug,
        "launch_id": document.folder.launch_id,
        "version": version.number,
        "is_current": version.number == history[-1].number,
        "original_filename": version.original_name,
        "size": version.size,
        "mime_type": version.content_type,
        "sha256_registered": version.sha256,
        "previous_version": ({"id": previous.id, "number": previous.number, "sha256_registered": previous.sha256} if previous else None),
        "uploader": {"id": version.uploaded_by, "name": uploader.name if uploader else "Compte indisponible"},
        "uploaded_at": version.created_at.isoformat(),
        "reviews": [{"decision": r.decision, "comment": r.comment,
                     "reviewed_at": r.reviewed_at.isoformat(),
                     "reviewer_name": (db.get(User, r.reviewed_by).name if db.get(User, r.reviewed_by) else "Compte indisponible")}
                    for r in reviews],
        "integrity": {**_verify_file(version), "checked_at": datetime.now(timezone.utc).isoformat()},
        "notice": "L’empreinte numérique confirme que le fichier conservé est identique à celui déposé. Ce n’est pas une signature électronique.",
    }
