"""Index trigramme pour la reconnaissance proactive des partenaires.

Révision : 0022
Précédente : 0021
"""
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade():
    # pg_trgm est déjà exigé depuis 0020 ; IF NOT EXISTS garde la migration
    # autonome pour une base restaurée depuis une sauvegarde partielle.
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE INDEX IF NOT EXISTS ix_business_partners_name_trgm "
               "ON business_partners USING gin (normalized_name gin_trgm_ops)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_business_partner_aliases_name_trgm "
               "ON business_partner_aliases USING gin (normalized_name gin_trgm_ops)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_business_partners_reference_lower "
               "ON business_partners (lower(business_reference))")


def downgrade():
    op.execute("DROP INDEX IF EXISTS ix_business_partners_reference_lower")
    op.execute("DROP INDEX IF EXISTS ix_business_partner_aliases_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_business_partners_name_trgm")
