"""Add farmer consent columns

Revision ID: l4a5b6c7d8e9
Revises: e981f39d041d
Create Date: 2026-12-30 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


revision = "l4a5b6c7d8e9"
down_revision = "e981f39d041d"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "whatsapp_user",
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "whatsapp_user",
        sa.Column(
            "consent_version",
            sqlmodel.sql.sqltypes.AutoString(length=32),
            nullable=True,
        ),
    )


def downgrade():
    op.drop_column("whatsapp_user", "consent_version")
    op.drop_column("whatsapp_user", "consented_at")
