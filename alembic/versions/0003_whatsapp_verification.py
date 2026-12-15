"""Persist WhatsApp phone verification results."""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "whatsapp_verification",
        sa.Column("fingerprint", sa.String(64), primary_key=True),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.Column("verified_at", sa.DateTime(), nullable=True),
    )


def downgrade():
    op.drop_table("whatsapp_verification")
