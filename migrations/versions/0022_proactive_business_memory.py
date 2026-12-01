"""Index trigramme pour la reconnaissance proactive des partenaires.

Révision : 0022
Précédente : 0021
"""
from alembic import op
import sqlalchemy as sa

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade():
    # pg_trgm est déjà exigé depuis 0020 ; IF NOT EXISTS garde la migration
    # autonome pour une base restaurée depuis une sauvegarde partielle.
    bind = op.get_bind()
    quote = bind.dialect.identifier_preparer.quote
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
    op.execute("CREATE INDEX IF NOT EXISTS ix_business_partners_name_trgm "
               f"ON business_partners USING gin (normalized_name {quote(schema)}.gin_trgm_ops)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_business_partner_aliases_name_trgm "
               f"ON business_partner_aliases USING gin (normalized_name {quote(schema)}.gin_trgm_ops)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_business_partners_reference_lower "
               "ON business_partners (lower(business_reference))")


def downgrade():
    op.execute("DROP INDEX IF EXISTS ix_business_partners_reference_lower")
    op.execute("DROP INDEX IF EXISTS ix_business_partner_aliases_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_business_partners_name_trgm")
