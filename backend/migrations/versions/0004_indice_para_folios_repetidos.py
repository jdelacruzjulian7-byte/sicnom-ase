"""indice para folios repetidos

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-08 20:57:36.767922
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index('ix_cfdis_folio', 'cfdis', ['rfc_emisor', 'serie', 'folio'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_cfdis_folio', table_name='cfdis')
