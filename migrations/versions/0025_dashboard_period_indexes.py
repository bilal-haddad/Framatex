"""Indexes for the month-scoped dashboard and permission joins.

The dashboard now filters its period in PostgreSQL.  These indexes are additive,
safe for existing installations, and do not alter rows or access semantics.
"""
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade():
    from app.core import PG_SCHEMA

    bind = op.get_bind()
    prefix = f'"{PG_SCHEMA}".' if PG_SCHEMA else ''
    # Partial indexes keep the hot dashboard predicates small while retaining
    # the existing standalone indexes used by other screens.
    op.execute(f"CREATE INDEX IF NOT EXISTS ix_launches_created_at ON {prefix}launches (created_at DESC)")
    op.execute(f"CREATE INDEX IF NOT EXISTS ix_launches_created_at_status ON {prefix}launches (created_at DESC, status)")
    op.execute(f"CREATE INDEX IF NOT EXISTS ix_launches_active_created_updated "
               f"ON {prefix}launches (created_at DESC, updated_at DESC) WHERE status <> 'Clôturé'")
    op.execute(f"CREATE INDEX IF NOT EXISTS ix_launch_assignments_user_launch_actions "
               f"ON {prefix}launch_assignments (user_id, launch_id) WHERE actions IS NOT NULL AND actions <> '[]'")
    op.execute(f"CREATE INDEX IF NOT EXISTS ix_launch_members_user_launch "
               f"ON {prefix}launch_members (user_id, launch_id)")


def downgrade():
    # Keep downgrade non-destructive for installations that may share these
    # indexes with operational queries.  A full restore remains the rollback
    # procedure documented for the release candidate.
    pass
