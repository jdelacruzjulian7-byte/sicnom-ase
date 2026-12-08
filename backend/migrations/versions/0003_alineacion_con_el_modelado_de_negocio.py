"""alineacion con el modelado de negocio

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-05 20:10:10.497140
"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('bitacora',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=True),
    sa.Column('usuario_email', sa.String(length=160), nullable=True),
    sa.Column('accion', sa.String(length=120), nullable=False),
    sa.Column('modulo', sa.String(length=30), nullable=False),
    sa.Column('detalle', sa.String(length=500), nullable=True),
    sa.Column('resultado', sa.String(length=10), nullable=False),
    sa.Column('ip', sa.String(length=45), nullable=True),
    sa.Column('creado_en', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_bitacora_creado_en'), 'bitacora', ['creado_en'], unique=False)
    op.create_index(op.f('ix_bitacora_modulo'), 'bitacora', ['modulo'], unique=False)
    op.create_index(op.f('ix_bitacora_resultado'), 'bitacora', ['resultado'], unique=False)
    op.create_index(op.f('ix_bitacora_usuario_id'), 'bitacora', ['usuario_id'], unique=False)
    op.create_table('cruces',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('rfc', sa.String(length=13), nullable=False),
    sa.Column('tipo', sa.String(length=25), nullable=False),
    sa.Column('periodo', sa.String(length=7), nullable=False),
    sa.Column('municipios_ids', sa.String(length=300), nullable=False),
    sa.Column('detalle', sa.String(length=500), nullable=False),
    sa.Column('monto', sa.Numeric(precision=18, scale=2), nullable=False),
    sa.Column('estatus', sa.String(length=10), nullable=False),
    sa.Column('creado_en', sa.DateTime(), nullable=False),
    sa.Column('revisado_por', sa.Integer(), nullable=True),
    sa.Column('revisado_en', sa.DateTime(), nullable=True),
    sa.Column('nota', sa.String(length=500), nullable=True),
    sa.ForeignKeyConstraint(['revisado_por'], ['usuarios.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tipo', 'rfc', 'periodo', name='uq_cruce')
    )
    op.create_index(op.f('ix_cruces_estatus'), 'cruces', ['estatus'], unique=False)
    op.create_index(op.f('ix_cruces_rfc'), 'cruces', ['rfc'], unique=False)
    op.create_index(op.f('ix_cruces_tipo'), 'cruces', ['tipo'], unique=False)
    op.create_table('empleados',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('municipio_id', sa.Integer(), nullable=False),
    sa.Column('rfc', sa.String(length=13), nullable=False),
    sa.Column('nombre', sa.String(length=300), nullable=True),
    sa.Column('curp', sa.String(length=18), nullable=True),
    sa.Column('num_empleado', sa.String(length=40), nullable=True),
    sa.Column('periodo', sa.String(length=7), nullable=True),
    sa.Column('monto_periodo', sa.Numeric(precision=18, scale=2), nullable=False),
    sa.Column('total_acumulado', sa.Numeric(precision=18, scale=2), nullable=False),
    sa.Column('cfdis', sa.Integer(), nullable=False),
    sa.Column('actualizado_en', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['municipio_id'], ['municipios.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('municipio_id', 'rfc', name='uq_empleado_municipio_rfc')
    )
    op.create_index(op.f('ix_empleados_municipio_id'), 'empleados', ['municipio_id'], unique=False)
    op.create_index(op.f('ix_empleados_rfc'), 'empleados', ['rfc'], unique=False)
    op.create_table('proveedores',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('municipio_id', sa.Integer(), nullable=False),
    sa.Column('rfc', sa.String(length=13), nullable=False),
    sa.Column('razon_social', sa.String(length=300), nullable=True),
    sa.Column('monto_facturado', sa.Numeric(precision=18, scale=2), nullable=False),
    sa.Column('cfdis', sa.Integer(), nullable=False),
    sa.Column('ultimo_concepto', sa.String(length=500), nullable=True),
    sa.Column('ultima_fecha', sa.DateTime(), nullable=True),
    sa.Column('actualizado_en', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['municipio_id'], ['municipios.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('municipio_id', 'rfc', name='uq_proveedor_municipio_rfc')
    )
    op.create_index(op.f('ix_proveedores_municipio_id'), 'proveedores', ['municipio_id'], unique=False)
    op.create_index(op.f('ix_proveedores_rfc'), 'proveedores', ['rfc'], unique=False)
    op.create_table('reportes_generados',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tipo', sa.String(length=15), nullable=False),
    sa.Column('formato', sa.String(length=5), nullable=False),
    sa.Column('periodo_inicio', sa.Date(), nullable=False),
    sa.Column('periodo_fin', sa.Date(), nullable=False),
    sa.Column('municipio_id', sa.Integer(), nullable=True),
    sa.Column('municipios', sa.String(length=300), nullable=False),
    sa.Column('total_validaciones', sa.Integer(), nullable=False),
    sa.Column('total_alertas', sa.Integer(), nullable=False),
    sa.Column('archivo', sa.String(length=100), nullable=False),
    sa.Column('tamano', sa.Integer(), nullable=False),
    sa.Column('generado_por', sa.Integer(), nullable=True),
    sa.Column('creado_en', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['generado_por'], ['usuarios.id'], ),
    sa.ForeignKeyConstraint(['municipio_id'], ['municipios.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_reportes_generados_creado_en'), 'reportes_generados', ['creado_en'], unique=False)
    op.create_index(op.f('ix_reportes_generados_municipio_id'), 'reportes_generados', ['municipio_id'], unique=False)
    op.create_table('xml_rechazados',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('carga_id', sa.Integer(), nullable=False),
    sa.Column('municipio_id', sa.Integer(), nullable=False),
    sa.Column('archivo', sa.String(length=255), nullable=False),
    sa.Column('causa', sa.String(length=12), nullable=False),
    sa.Column('motivo', sa.String(length=300), nullable=False),
    sa.Column('contenido', sa.Text(), nullable=True),
    sa.Column('creado_en', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['carga_id'], ['cargas.id'], ),
    sa.ForeignKeyConstraint(['municipio_id'], ['municipios.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_xml_rechazados_carga_id'), 'xml_rechazados', ['carga_id'], unique=False)
    op.create_index(op.f('ix_xml_rechazados_municipio_id'), 'xml_rechazados', ['municipio_id'], unique=False)
    op.create_table('alertas',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('clave', sa.String(length=80), nullable=False),
    sa.Column('tipo', sa.String(length=25), nullable=False),
    sa.Column('descripcion', sa.String(length=500), nullable=False),
    sa.Column('creada_en', sa.DateTime(), nullable=False),
    sa.Column('municipio_id', sa.Integer(), nullable=True),
    sa.Column('estatus', sa.String(length=10), nullable=False),
    sa.Column('cfdi_id', sa.Integer(), nullable=True),
    sa.Column('cruce_id', sa.Integer(), nullable=True),
    sa.Column('rechazo_id', sa.Integer(), nullable=True),
    sa.Column('atendida_por', sa.Integer(), nullable=True),
    sa.Column('atendida_en', sa.DateTime(), nullable=True),
    sa.Column('nota', sa.String(length=500), nullable=True),
    sa.ForeignKeyConstraint(['atendida_por'], ['usuarios.id'], ),
    sa.ForeignKeyConstraint(['cfdi_id'], ['cfdis.id'], ),
    sa.ForeignKeyConstraint(['cruce_id'], ['cruces.id'], ),
    sa.ForeignKeyConstraint(['municipio_id'], ['municipios.id'], ),
    sa.ForeignKeyConstraint(['rechazo_id'], ['xml_rechazados.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('clave')
    )
    op.create_index(op.f('ix_alertas_creada_en'), 'alertas', ['creada_en'], unique=False)
    op.create_index(op.f('ix_alertas_estatus'), 'alertas', ['estatus'], unique=False)
    op.create_index(op.f('ix_alertas_municipio_id'), 'alertas', ['municipio_id'], unique=False)
    op.create_index(op.f('ix_alertas_tipo'), 'alertas', ['tipo'], unique=False)
    op.create_table('validaciones_sat',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('cfdi_id', sa.Integer(), nullable=False),
    sa.Column('estatus', sa.String(length=30), nullable=False),
    sa.Column('codigo_respuesta', sa.String(length=200), nullable=True),
    sa.Column('detalle', sa.String(length=300), nullable=True),
    sa.Column('fecha_consulta', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['cfdi_id'], ['cfdis.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_validaciones_sat_cfdi_id'), 'validaciones_sat', ['cfdi_id'], unique=False)
    op.create_index(op.f('ix_validaciones_sat_fecha_consulta'), 'validaciones_sat', ['fecha_consulta'], unique=False)
    op.add_column('cfdis', sa.Column('periodo', sa.String(length=7), nullable=True))
    op.add_column('cfdis', sa.Column('concepto', sa.String(length=500), nullable=True))
    op.create_index('ix_cfdis_cruce', 'cfdis', ['tipo', 'periodo', 'rfc_receptor'], unique=False)
    op.create_index(op.f('ix_cfdis_periodo'), 'cfdis', ['periodo'], unique=False)
    # batch_alter_table: funciona igual en PostgreSQL y en SQLite (que no soporta ALTER ... ADD CONSTRAINT)
    with op.batch_alter_table('municipios') as batch:
        batch.add_column(sa.Column('clave_inegi', sa.String(length=10), nullable=True))
        batch.add_column(sa.Column('region', sa.String(length=20), nullable=True))
        batch.add_column(sa.Column('estatus', sa.String(length=10), server_default='activo', nullable=False))
        batch.create_unique_constraint('uq_municipios_clave_inegi', ['clave_inegi'])
    # Los CFDI de nómina ya cargados reciben su periodo (AAAA-MM) a partir de la fecha final de pago.
    op.execute("UPDATE cfdis SET periodo = substr(CAST(fecha_final_pago AS VARCHAR(10)), 1, 7) "
               "WHERE fecha_final_pago IS NOT NULL")


def downgrade() -> None:
    # WARNING: constraint name is None; this directive will fail as
    # rendered.  Add a name, or use a naming convention; see
    # https://alembic.sqlalchemy.org/en/latest/naming.html
    with op.batch_alter_table('municipios') as batch:
        batch.drop_constraint('uq_municipios_clave_inegi', type_='unique')
        batch.drop_column('estatus')
        batch.drop_column('region')
        batch.drop_column('clave_inegi')
    op.drop_index(op.f('ix_cfdis_periodo'), table_name='cfdis')
    op.drop_index('ix_cfdis_cruce', table_name='cfdis')
    op.drop_column('cfdis', 'concepto')
    op.drop_column('cfdis', 'periodo')
    op.drop_index(op.f('ix_validaciones_sat_fecha_consulta'), table_name='validaciones_sat')
    op.drop_index(op.f('ix_validaciones_sat_cfdi_id'), table_name='validaciones_sat')
    op.drop_table('validaciones_sat')
    op.drop_index(op.f('ix_alertas_tipo'), table_name='alertas')
    op.drop_index(op.f('ix_alertas_municipio_id'), table_name='alertas')
    op.drop_index(op.f('ix_alertas_estatus'), table_name='alertas')
    op.drop_index(op.f('ix_alertas_creada_en'), table_name='alertas')
    op.drop_table('alertas')
    op.drop_index(op.f('ix_xml_rechazados_municipio_id'), table_name='xml_rechazados')
    op.drop_index(op.f('ix_xml_rechazados_carga_id'), table_name='xml_rechazados')
    op.drop_table('xml_rechazados')
    op.drop_index(op.f('ix_reportes_generados_municipio_id'), table_name='reportes_generados')
    op.drop_index(op.f('ix_reportes_generados_creado_en'), table_name='reportes_generados')
    op.drop_table('reportes_generados')
    op.drop_index(op.f('ix_proveedores_rfc'), table_name='proveedores')
    op.drop_index(op.f('ix_proveedores_municipio_id'), table_name='proveedores')
    op.drop_table('proveedores')
    op.drop_index(op.f('ix_empleados_rfc'), table_name='empleados')
    op.drop_index(op.f('ix_empleados_municipio_id'), table_name='empleados')
    op.drop_table('empleados')
    op.drop_index(op.f('ix_cruces_tipo'), table_name='cruces')
    op.drop_index(op.f('ix_cruces_rfc'), table_name='cruces')
    op.drop_index(op.f('ix_cruces_estatus'), table_name='cruces')
    op.drop_table('cruces')
    op.drop_index(op.f('ix_bitacora_usuario_id'), table_name='bitacora')
    op.drop_index(op.f('ix_bitacora_resultado'), table_name='bitacora')
    op.drop_index(op.f('ix_bitacora_modulo'), table_name='bitacora')
    op.drop_index(op.f('ix_bitacora_creado_en'), table_name='bitacora')
    op.drop_table('bitacora')
