"""Messagerie sortante, outbox et automatisations.

Révision : 0023
Précédente : 0022
"""
from alembic import op
import sqlalchemy as sa

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("email_templates",
        sa.Column("key", sa.String(80), primary_key=True), sa.Column("name", sa.String(160), nullable=False),
        sa.Column("subject_template", sa.String(300), nullable=False), sa.Column("text_template", sa.Text(), nullable=False),
        sa.Column("html_template", sa.Text(), nullable=False), sa.Column("allowed_variables_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("email_automation_rules",
        sa.Column("event_name", sa.String(100), primary_key=True), sa.Column("name", sa.String(180), nullable=False),
        sa.Column("recipient_kind", sa.String(40), nullable=False),
        sa.Column("template_key", sa.String(80), sa.ForeignKey("email_templates.key"), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reminder_minutes", sa.Integer(), nullable=True), sa.Column("last_executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"), sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("outgoing_emails",
        sa.Column("id", sa.String(36), primary_key=True), sa.Column("idempotency_key", sa.String(180), nullable=False),
        sa.Column("status", sa.String(32), nullable=False), sa.Column("origin", sa.String(20), nullable=False),
        sa.Column("mode", sa.String(20), nullable=False), sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("event_key", sa.String(220), nullable=True), sa.Column("from_address", sa.String(254), nullable=False),
        sa.Column("from_name", sa.String(160), nullable=False), sa.Column("to_json", sa.Text(), nullable=False),
        sa.Column("cc_json", sa.Text(), nullable=False), sa.Column("bcc_json", sa.Text(), nullable=False),
        sa.Column("recipient_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("subject", sa.String(300), nullable=False), sa.Column("text_body", sa.Text(), nullable=False),
        sa.Column("html_body", sa.Text(), nullable=False), sa.Column("signature", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("recipient_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("client_id", sa.String(36), sa.ForeignKey("client_accounts.id"), nullable=True),
        sa.Column("launch_id", sa.String(36), sa.ForeignKey("launches.id"), nullable=True),
        sa.Column("template_id", sa.String(80), sa.ForeignKey("email_templates.key"), nullable=True),
        sa.Column("automation_rule_id", sa.String(100), sa.ForeignKey("email_automation_rules.event_name"), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True), sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"), sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("locked_by", sa.String(80), nullable=True), sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True), sa.Column("smtp_message_id", sa.String(300), nullable=True),
        sa.Column("accepted_recipients_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("rejected_recipients_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True), sa.Column("last_error_code", sa.String(80), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True), sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_outgoing_email_idempotency"))
    op.create_index("ix_outgoing_email_queue", "outgoing_emails", ["status", "next_attempt_at", "created_at"])
    op.create_index("ix_outgoing_email_history", "outgoing_emails", ["created_at", "status", "origin"])
    op.create_index("ix_outgoing_email_launch", "outgoing_emails", ["launch_id", "created_at"])
    op.create_index(op.f("ix_outgoing_emails_event_key"), "outgoing_emails", ["event_key"])
    op.create_index(op.f("ix_outgoing_emails_client_id"), "outgoing_emails", ["client_id"])
    op.create_index(op.f("ix_outgoing_emails_recipient_user_id"), "outgoing_emails", ["recipient_user_id"])
    op.create_table("outgoing_email_attachments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email_id", sa.String(36), sa.ForeignKey("outgoing_emails.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_version_id", sa.String(36), sa.ForeignKey("document_versions.id"), nullable=False),
        sa.Column("filename", sa.String(250), nullable=False), sa.Column("content_type", sa.String(120), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False), sa.Column("sha256", sa.String(64), nullable=False),
        sa.UniqueConstraint("email_id", "document_version_id", name="uq_email_attachment_version"))
    op.create_index(op.f("ix_outgoing_email_attachments_email_id"), "outgoing_email_attachments", ["email_id"])
    op.create_table("email_delivery_attempts",
        sa.Column("id", sa.String(36), primary_key=True), sa.Column("email_id", sa.String(36), sa.ForeignKey("outgoing_emails.id", ondelete="CASCADE"), nullable=False),
        sa.Column("worker_id", sa.String(80), nullable=False), sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String(40), nullable=False), sa.Column("error_code", sa.String(80), nullable=True),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""), sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_email_attempt_message", "email_delivery_attempts", ["email_id", "started_at"])
    op.create_table("email_system_state",
        sa.Column("id", sa.String(20), primary_key=True), sa.Column("suspended", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("suspension_reason", sa.Text(), nullable=False, server_default=""), sa.Column("worker_id", sa.String(80), nullable=True),
        sa.Column("worker_heartbeat_at", sa.DateTime(timezone=True), nullable=True), sa.Column("last_smtp_test_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_smtp_test_ok", sa.Boolean(), nullable=True), sa.Column("last_error", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    for table in ("email_delivery_attempts", "outgoing_email_attachments", "outgoing_emails",
                  "email_system_state", "email_automation_rules", "email_templates"):
        op.drop_table(table)
