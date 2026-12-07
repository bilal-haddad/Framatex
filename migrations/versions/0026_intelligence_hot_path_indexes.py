"""Indexes for bounded memory, FAQ and document intelligence lookups.

These are additive PostgreSQL indexes only. They reduce repeated scans on the
hot paths without changing permissions, rows or search semantics.
"""
from alembic import op


revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade():
    from app.core import PG_SCHEMA

    prefix = f'"{PG_SCHEMA}".' if PG_SCHEMA else ''
    op.execute(
        f"CREATE INDEX IF NOT EXISTS ix_experience_notes_partner_status_importance "
        f"ON {prefix}internal_experience_notes (partner_id, status, importance)"
    )
    op.execute(
        f"CREATE INDEX IF NOT EXISTS ix_document_passages_version_position "
        f"ON {prefix}document_passages (version_id, position)"
    )
    op.execute(
        f"CREATE INDEX IF NOT EXISTS ix_document_index_jobs_status_available "
        f"ON {prefix}document_index_jobs (status, available_at)"
    )


def downgrade():
    # Keep downgrade non-destructive for installations sharing these indexes.
    pass
