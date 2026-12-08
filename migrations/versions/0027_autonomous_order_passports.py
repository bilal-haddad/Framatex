"""Persist the selected, self-contained offline QR passport per launch."""
from alembic import op
import sqlalchemy as sa

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade():
    from app.core import PG_SCHEMA
    from sqlalchemy import inspect
    bind = op.get_bind()
    # Revision 0024 uses Base.metadata.create_all() to reconcile historical
    # installation graphs. On a fresh database that may already have created
    # this newly registered model table before revision 0027 is reached.
    if inspect(bind).has_table("autonomous_order_passports", schema=PG_SCHEMA or None):
        return
    launches = f"{PG_SCHEMA}.launches.id" if PG_SCHEMA else "launches.id"
    users = f"{PG_SCHEMA}.users.id" if PG_SCHEMA else "users.id"
    op.create_table(
        "autonomous_order_passports",
        sa.Column("launch_id", sa.String(36), nullable=False),
        sa.Column("fields_json", sa.Text(), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("png", sa.LargeBinary(), nullable=False),
        sa.Column("data_fingerprint", sa.String(64), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("generated_by", sa.String(36), nullable=False),
        sa.ForeignKeyConstraint(["launch_id"], [launches], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["generated_by"], [users]),
        sa.PrimaryKeyConstraint("launch_id"),
        schema=PG_SCHEMA or None,
    )


def downgrade():
    # Retain saved QR payloads on downgrade; deleting printed-passport history
    # would be an avoidable data-loss action.
    pass
