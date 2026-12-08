"""intentos de login

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-05 13:01:35.274629
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('intentos_login',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=160), nullable=False),
    sa.Column('ip', sa.String(length=45), nullable=False),
    sa.Column('creado_en', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_intentos_login_creado_en'), 'intentos_login', ['creado_en'], unique=False)
    op.create_index(op.f('ix_intentos_login_email'), 'intentos_login', ['email'], unique=False)
    op.create_index(op.f('ix_intentos_login_ip'), 'intentos_login', ['ip'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_intentos_login_ip'), table_name='intentos_login')
    op.drop_index(op.f('ix_intentos_login_email'), table_name='intentos_login')
    op.drop_index(op.f('ix_intentos_login_creado_en'), table_name='intentos_login')
    op.drop_table('intentos_login')
