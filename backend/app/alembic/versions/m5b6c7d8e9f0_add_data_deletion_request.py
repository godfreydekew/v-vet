"""Add data deletion request table

A farmer can ask on WhatsApp for their records to be deleted. This table
stores that request. It does not delete the farmer or their animals.

Revision ID: m5b6c7d8e9f0
Revises: e981f39d041d
Create Date: 2026-12-30 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


revision = "m5b6c7d8e9f0"
down_revision = "e981f39d041d"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "data_deletion_request",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("whatsapp_user_id", sa.Uuid(), nullable=False),
        sa.Column("phone", sqlmodel.sql.sqltypes.AutoString(length=20), nullable=False),
        sa.Column("status", sqlmodel.sql.sqltypes.AutoString(length=20), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["whatsapp_user_id"], ["whatsapp_user.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_data_deletion_request_whatsapp_user_id",
        "data_deletion_request",
        ["whatsapp_user_id"],
    )
    op.create_index(
        "ix_data_deletion_request_phone",
        "data_deletion_request",
        ["phone"],
    )


def downgrade():
    op.drop_index("ix_data_deletion_request_phone", table_name="data_deletion_request")
    op.drop_index(
        "ix_data_deletion_request_whatsapp_user_id",
        table_name="data_deletion_request",
    )
    op.drop_table("data_deletion_request")
