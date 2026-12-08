"""esquema base

Es idempotente: en bases creadas antes de usar Alembic (con create_all) solo crea las tablas que falten,
sin tocar las que ya existen.

Revision ID: 0001
Revises: 
Create Date: 2026-10-05 13:01:15.776931
"""
from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def _falta(tabla: str) -> bool:
    return not sa.inspect(op.get_bind()).has_table(tabla)


def upgrade() -> None:
    if _falta('lista_69b'):
        op.create_table('lista_69b',
        sa.Column('rfc', sa.String(length=13), nullable=False),
        sa.Column('nombre', sa.String(length=300), nullable=True),
        sa.Column('situacion', sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint('rfc')
        )
    if _falta('municipios'):
        op.create_table('municipios',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(length=120), nullable=False),
        sa.Column('rfc', sa.String(length=13), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('nombre')
        )
    if _falta('usuarios'):
        op.create_table('usuarios',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(length=120), nullable=False),
        sa.Column('email', sa.String(length=160), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('rol', sa.String(length=10), nullable=False),
        sa.Column('activo', sa.Boolean(), nullable=False),
        sa.Column('creado_en', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_usuarios_email'), 'usuarios', ['email'], unique=True)
        op.create_table('cargas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('municipio_id', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('creada_en', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('total_archivos', sa.Integer(), nullable=False),
        sa.Column('procesados', sa.Integer(), nullable=False),
        sa.Column('duplicados', sa.Integer(), nullable=False),
        sa.Column('con_error', sa.Integer(), nullable=False),
        sa.Column('estado', sa.String(length=20), nullable=False),
        sa.ForeignKeyConstraint(['municipio_id'], ['municipios.id'], ),
        sa.PrimaryKeyConstraint('id')
        )
        op.create_table('cfdis',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('carga_id', sa.Integer(), nullable=False),
        sa.Column('municipio_id', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('uuid', sa.String(length=36), nullable=False),
        sa.Column('version', sa.String(length=5), nullable=False),
        sa.Column('tipo_comprobante', sa.String(length=2), nullable=False),
        sa.Column('fecha', sa.DateTime(), nullable=False),
        sa.Column('serie', sa.String(length=25), nullable=True),
        sa.Column('folio', sa.String(length=40), nullable=True),
        sa.Column('moneda', sa.String(length=5), nullable=True),
        sa.Column('subtotal', sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column('total', sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column('rfc_emisor', sa.String(length=13), nullable=False),
        sa.Column('nombre_emisor', sa.String(length=300), nullable=True),
        sa.Column('rfc_receptor', sa.String(length=13), nullable=False),
        sa.Column('nombre_receptor', sa.String(length=300), nullable=True),
        sa.Column('curp_receptor', sa.String(length=18), nullable=True),
        sa.Column('num_empleado', sa.String(length=40), nullable=True),
        sa.Column('fecha_inicial_pago', sa.Date(), nullable=True),
        sa.Column('fecha_final_pago', sa.Date(), nullable=True),
        sa.Column('total_percepciones', sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column('total_deducciones', sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column('estatus_sat', sa.String(length=30), nullable=False),
        sa.Column('estatus_sat_detalle', sa.String(length=300), nullable=True),
        sa.Column('validado_en', sa.DateTime(), nullable=True),
        sa.Column('xml', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['carga_id'], ['cargas.id'], ),
        sa.ForeignKeyConstraint(['municipio_id'], ['municipios.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('uuid')
        )
        op.create_index(op.f('ix_cfdis_carga_id'), 'cfdis', ['carga_id'], unique=False)
        op.create_index(op.f('ix_cfdis_curp_receptor'), 'cfdis', ['curp_receptor'], unique=False)
        op.create_index(op.f('ix_cfdis_estatus_sat'), 'cfdis', ['estatus_sat'], unique=False)
        op.create_index(op.f('ix_cfdis_municipio_id'), 'cfdis', ['municipio_id'], unique=False)
        op.create_index(op.f('ix_cfdis_rfc_emisor'), 'cfdis', ['rfc_emisor'], unique=False)
        op.create_index(op.f('ix_cfdis_rfc_receptor'), 'cfdis', ['rfc_receptor'], unique=False)
        op.create_index(op.f('ix_cfdis_tipo'), 'cfdis', ['tipo'], unique=False)
        op.create_table('analisis_riesgo',
        sa.Column('cfdi_id', sa.Integer(), nullable=False),
        sa.Column('score', sa.Integer(), nullable=False),
        sa.Column('nivel', sa.String(length=10), nullable=False),
        sa.Column('motivos', sa.Text(), nullable=False),
        sa.Column('analizado_en', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['cfdi_id'], ['cfdis.id'], ),
        sa.PrimaryKeyConstraint('cfdi_id')
        )
        op.create_index(op.f('ix_analisis_riesgo_nivel'), 'analisis_riesgo', ['nivel'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_analisis_riesgo_nivel'), table_name='analisis_riesgo')
    op.drop_table('analisis_riesgo')
    op.drop_index(op.f('ix_cfdis_tipo'), table_name='cfdis')
    op.drop_index(op.f('ix_cfdis_rfc_receptor'), table_name='cfdis')
    op.drop_index(op.f('ix_cfdis_rfc_emisor'), table_name='cfdis')
    op.drop_index(op.f('ix_cfdis_municipio_id'), table_name='cfdis')
    op.drop_index(op.f('ix_cfdis_estatus_sat'), table_name='cfdis')
    op.drop_index(op.f('ix_cfdis_curp_receptor'), table_name='cfdis')
    op.drop_index(op.f('ix_cfdis_carga_id'), table_name='cfdis')
    op.drop_table('cfdis')
    op.drop_table('cargas')
    op.drop_index(op.f('ix_usuarios_email'), table_name='usuarios')
    op.drop_table('usuarios')
    op.drop_table('municipios')
    op.drop_table('lista_69b')
