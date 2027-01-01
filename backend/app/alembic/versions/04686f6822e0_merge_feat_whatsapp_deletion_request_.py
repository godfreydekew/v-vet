"""Merge feat/whatsapp-deletion-request and feat/farmer-data-consent alembic heads

Revision ID: 04686f6822e0
Revises: l4a5b6c7d8e9, m5b6c7d8e9f0
Create Date: 2027-01-01 14:28:17.116195

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '04686f6822e0'
down_revision = ('l4a5b6c7d8e9', 'm5b6c7d8e9f0')
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
