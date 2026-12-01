"""Converge Bilal and Rudolf installations without renumbering applied revisions.

Both histories used 0022 and 0023 for different objects.  This revision is
therefore deliberately defensive: it creates every missing metadata table and
the proactive recognition indexes, without dropping or rewriting existing rows.
"""
from alembic import op
import sqlalchemy as sa

revision = "0024"
down_revision = "0022_preventive_alerts"
branch_labels = None
depends_on = None


def upgrade():
    from app.core import Base, PG_SCHEMA

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    prefix = f'"{PG_SCHEMA}".' if PG_SCHEMA else ''
    schema = bind.execute(sa.text(
        "SELECT n.nspname FROM pg_extension e "
        "JOIN pg_namespace n ON n.oid = e.extnamespace "
        "WHERE e.extname = 'pg_trgm'"
    )).scalar()
    if not schema:
        bind.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public")
        schema = bind.execute(sa.text(
            "SELECT n.nspname FROM pg_extension e "
            "JOIN pg_namespace n ON n.oid = e.extnamespace "
            "WHERE e.extname = 'pg_trgm'"
        )).scalar()
    if not schema:
        raise RuntimeError("Extension PostgreSQL 'pg_trgm' introuvable après installation")
    quote = bind.dialect.identifier_preparer.quote
    op.execute("CREATE INDEX IF NOT EXISTS ix_business_partners_name_trgm "
               f"ON {prefix}business_partners USING gin (normalized_name {quote(schema)}.gin_trgm_ops)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_business_partner_aliases_name_trgm "
               f"ON {prefix}business_partner_aliases USING gin (normalized_name {quote(schema)}.gin_trgm_ops)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_business_partners_reference_lower "
               f"ON {prefix}business_partners (lower(business_reference))")
    op.execute(f"INSERT INTO {prefix}document_index_jobs (version_id) "
               f"SELECT v.id FROM {prefix}document_versions v "
               f"JOIN {prefix}documents d ON d.id = v.document_id "
               "WHERE v.deleted_at IS NULL AND d.deleted_at IS NULL ON CONFLICT DO NOTHING")


def downgrade():
    raise RuntimeError(
        "Retour automatique interdit : 0024 réconcilie deux historiques déjà déployés. "
        "Restaurer ensemble la sauvegarde PostgreSQL et le stockage documentaire."
    )
