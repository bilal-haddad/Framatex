"""Index Framatex document versions outside the web process."""
from __future__ import annotations

import argparse
import logging
import os
import time
from contextlib import nullcontext
from datetime import timedelta
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory

from fastapi import HTTPException
from sqlalchemy import delete, insert, select, text
from sqlalchemy.exc import OperationalError

from . import blob_backend
from .core import DATA_DIR, SessionLocal, utcnow
from .document_embeddings import EmbeddingUnavailable, configured
from .document_index_models import DocumentIndexJob, DocumentPassage
from .document_intake import read_safely
from .document_intake_models import DocumentIdentification
from .document_passages import passages
from .document_search import index_document_version
from .intake import MAX_ANALYSIS_BYTES
from .models import Document, DocumentVersion

LOG = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
RETRYABLE_ANALYSIS = {
    "busy", "analysis_failed", "analysis_timeout", "document_timeout", "ocr_timeout", "paddle_unavailable", "paddle_failed",
    "tesseract_missing", "tesseract_misconfigured", "ocr_language_missing", "unreadable",
}
PADDLE_FAILURES = {"paddle_unavailable", "paddle_failed", "analysis_failed", "analysis_timeout"}
NEEDS_READING = RETRYABLE_ANALYSIS | {"ocr_required", "page_unreadable"}


def claim():
    lease = token_hex(16)
    duration = max(900, int(os.getenv("FRAMATEX_PADDLE_TIMEOUT_SECONDS", "180")) + 600)
    with SessionLocal.begin() as db:
        db.execute(text("""
            UPDATE document_index_jobs SET available_at = NULL, lease = NULL, status = 'failed'
            WHERE attempts >= :maximum AND available_at <= now()
        """), {"maximum": MAX_ATTEMPTS})
        job = db.execute(text("""
            UPDATE document_index_jobs j
            SET lease = :lease, attempts = j.attempts + 1, status = 'processing',
                available_at = now() + make_interval(secs => :duration)
            WHERE j.version_id = (
                SELECT q.version_id FROM document_index_jobs q
                JOIN document_versions v ON v.id = q.version_id
                JOIN documents d ON d.id = v.document_id
                WHERE q.available_at <= now() AND v.deleted_at IS NULL AND d.deleted_at IS NULL
                ORDER BY q.available_at, q.version_id LIMIT 1 FOR UPDATE OF q SKIP LOCKED
            )
            RETURNING j.version_id
        """), {"lease": lease, "duration": duration}).scalar_one_or_none()
    return (job, lease) if job else None


def _load(version_id):
    with SessionLocal() as db:
        return db.execute(select(
            DocumentVersion.original_name, DocumentVersion.disk_name, DocumentVersion.size,
            DocumentVersion.sha256, DocumentIdentification.analysis,
        ).outerjoin(DocumentIdentification, DocumentIdentification.version_id == DocumentVersion.id)
          .where(DocumentVersion.id == version_id)).one_or_none()


def _extract(row, ocr_backend):
    previous = row.analysis or {}
    limitations = {item["code"] for item in previous.get("limitations", [])}
    if previous.get("sources") and not limitations & NEEDS_READING:
        return previous, False
    if row.size > MAX_ANALYSIS_BYTES:
        return previous, False
    remote = blob_backend.remote_enabled()
    with (TemporaryDirectory(prefix="framatex-index-") if remote else nullcontext(DATA_DIR / "files")) as directory:
        path = blob_backend.resolve(Path(directory), row.disk_name)
        fresh = read_safely(path, row.original_name, ocr_backend=ocr_backend)
        issues = {item["code"] for item in fresh.get("limitations", [])}
        if ocr_backend == "paddle" and issues & PADDLE_FAILURES:
            fallback = read_safely(path, row.original_name, ocr_backend="tesseract")
            if any(source["method"].endswith("_ocr") and source["text"].strip()
                   for source in fallback.get("sources", [])):
                fresh = fallback
                fresh["warnings"].append("PaddleOCR indisponible. Le scan a été lu avec Tesseract.")
                issues = {item["code"] for item in fresh.get("limitations", [])}
    if fresh.get("sha256") != row.sha256:
        LOG.warning("Lecture incomplète ou empreinte incohérente pour une version documentaire.")
        return previous, True
    if not fresh.get("sources") and previous.get("sources"):
        return previous, bool(issues & RETRYABLE_ANALYSIS)
    return fresh, bool(issues & RETRYABLE_ANALYSIS)


def _index_passages(analysis, service):
    rows = [{"position": i, "content": content, "location": location,
             "embedding": None, "embedding_model": None}
            for i, (content, location) in enumerate(passages(analysis))]
    failed = False
    if service:
        # Dense retrieval covers the first 256 passages. The full supported text remains searchable.
        for offset in range(0, min(len(rows), 256), 64):
            batch = rows[offset:offset + 64]
            try:
                vectors = service.embed([row["content"] for row in batch])
            except EmbeddingUnavailable:
                failed = True
                break
            for row, vector in zip(batch, vectors):
                row.update(embedding=vector, embedding_model=service.model)
    return rows, failed


def finish(version_id, lease, analysis, rows, retry):
    with SessionLocal.begin() as db:
        version = db.scalar(select(DocumentVersion).where(DocumentVersion.id == version_id)
                            .with_for_update(read=True, key_share=True))
        job = db.scalar(select(DocumentIndexJob).where(DocumentIndexJob.version_id == version_id,
                                                        DocumentIndexJob.lease == lease).with_for_update())
        if not job or not version:
            return
        if version.deleted_at or version.document.deleted_at:
            job.status, job.lease, job.available_at = "pending", None, utcnow()
            job.attempts -= 1
            return
        if rows:
            db.execute(delete(DocumentPassage).where(DocumentPassage.version_id == version_id))
            db.execute(insert(DocumentPassage), [{**row, "version_id": version_id} for row in rows])
            index_document_version(db, version, analysis)
        if analysis and (rows or not job.analysis):
            job.analysis = {key: value for key, value in analysis.items()
                            if key not in {"comparison_text", "comparison_lines", "relationships"}}
        job.lease, job.available_at = None, None
        if retry and job.attempts < MAX_ATTEMPTS:
            job.status = "pending"
            job.available_at = utcnow() + timedelta(seconds=30 * 2 ** (job.attempts - 1))
        else:
            job.status = ("partial" if rows else "failed") if retry else ("indexed" if rows else "no_text")


def process(job, ocr_backend, service):
    version_id, lease = job
    try:
        row = _load(version_id)
        if row is None:
            return
        analysis, retry = _extract(row, ocr_backend)
        rows, embedding_failed = _index_passages(analysis, service)
    except (HTTPException, OSError, RuntimeError, ValueError) as exc:
        LOG.warning("Indexation de document interrompue (%s, version %s)", type(exc).__name__, version_id)
        finish(version_id, lease, {}, [], True)
        return
    finish(version_id, lease, analysis, rows, retry or embedding_failed)


def prepare(*, reindex=False, retry=False):
    with SessionLocal.begin() as db:
        db.execute(text("""
            INSERT INTO document_index_jobs (version_id)
            SELECT v.id FROM document_versions v JOIN documents d ON d.id = v.document_id
            WHERE v.deleted_at IS NULL AND d.deleted_at IS NULL ON CONFLICT DO NOTHING
        """))
        if reindex or retry:
            db.execute(text("""
                UPDATE document_index_jobs SET status = 'pending', attempts = 0, available_at = now()
                WHERE lease IS NULL AND available_at IS NULL
                  AND (:all OR status IN ('failed', 'partial'))
            """), {"all": reindex})


def main():
    from .core import IS_POSTGRES
    from .migrate import postgresql_heads

    parser = argparse.ArgumentParser(description="Indexe les documents Framatex publiés.")
    parser.add_argument("--once", action="store_true", help="Traiter la file disponible puis quitter.")
    parser.add_argument("--retry", action="store_true", help="Relancer les indexations échouées ou partielles.")
    parser.add_argument("--reindex", action="store_true", help="Reconstruire les passages et vecteurs existants.")
    parser.add_argument("--ocr", choices=["paddle", "tesseract"], default="paddle")
    args = parser.parse_args()
    if not IS_POSTGRES:
        parser.error("PostgreSQL requis")
    current, head = postgresql_heads()
    if current != head:
        parser.error("Appliquez la migration PostgreSQL avant de lancer le worker.")
    logging.basicConfig(level=logging.INFO)
    blob_backend.validate_configuration()
    prepare(reindex=args.reindex, retry=args.retry)
    service = configured()
    count = 0
    while True:
        try:
            job = claim()
            if job:
                process(job, args.ocr, service)
                count += 1
                continue
        except OperationalError:
            if args.once:
                raise
            LOG.warning("Base momentanément indisponible pour l’indexation.")
            time.sleep(10)
            continue
        if args.once:
            LOG.info("%s version(s) traitée(s).", count)
            return
        else:
            time.sleep(3)


if __name__ == "__main__":
    main()
