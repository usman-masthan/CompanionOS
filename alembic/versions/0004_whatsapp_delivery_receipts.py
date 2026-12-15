"""Keep Meta message IDs and signed delivery receipts."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("whatsapp_jobs", sa.Column("provider_message_id", sa.String(255)))
    op.create_index("ix_whatsapp_jobs_provider_message_id", "whatsapp_jobs", ["provider_message_id"], unique=True)
    op.create_table(
        "whatsapp_delivery",
        sa.Column("provider_id", sa.String(255), primary_key=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("recorded_at", sa.DateTime(), nullable=False),
    )
    op.execute("UPDATE whatsapp_jobs SET status = 'accepted' WHERE status = 'sent'")
    op.execute("UPDATE whatsapp_jobs SET status = 'dead_letter' WHERE status = 'failed'")


def downgrade():
    op.execute("UPDATE whatsapp_jobs SET status = 'sent' WHERE status = 'accepted'")
    op.execute("UPDATE whatsapp_jobs SET status = 'failed' WHERE status = 'dead_letter'")
    op.drop_table("whatsapp_delivery")
    op.drop_index("ix_whatsapp_jobs_provider_message_id", table_name="whatsapp_jobs")
    op.drop_column("whatsapp_jobs", "provider_message_id")
