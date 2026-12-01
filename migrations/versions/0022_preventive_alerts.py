"""Add human validation and preventive alerts to business memory notes."""

from alembic import op
import sqlalchemy as sa

revision = "0022_preventive_alerts"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade():
    from app.core import PG_SCHEMA

    table = "internal_experience_notes"
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table, schema=PG_SCHEMA)}
    for column in (
        sa.Column("validation_status", sa.String(12), nullable=False, server_default="pending"),
        sa.Column("preventive_alert_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    ):
        if column.name not in existing:
            op.add_column(table, column, schema=PG_SCHEMA)


def downgrade():
    from app.core import PG_SCHEMA

    notes = sa.table("internal_experience_notes", sa.column("validation_status"), sa.column("preventive_alert_enabled"), schema=PG_SCHEMA)
    populated = sa.or_(notes.c.validation_status != "pending", notes.c.preventive_alert_enabled.is_(True))
    if op.get_bind().scalar(sa.select(sa.literal(1)).where(populated).limit(1)):
        raise RuntimeError("Retour arrière refusé : des données de mémoire métier seraient perdues.")
    for name in ("preventive_alert_enabled", "validation_status"):
        op.drop_column(notes.name, name, schema=PG_SCHEMA)
