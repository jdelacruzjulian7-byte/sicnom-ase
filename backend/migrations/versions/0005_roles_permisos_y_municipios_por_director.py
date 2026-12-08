"""roles y permisos dinamicos, municipios asignados al director y ambito de reportes

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-08 12:30:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

PERMISOS = [
    ("comprobantes_ver", "Consultar comprobantes", "Comprobantes", "Ver cargas, XML, comprobantes y validaciones."),
    ("cargar", "Cargar comprobantes", "Carga", "Subir archivos XML y realizar cargas."),
    ("cruces", "Cruces de RFC", "Cruces", "Ejecutar y consultar los cruces de RFC."),
    ("alertas_ver", "Ver alertas", "Alertas", "Consultar las alertas del sistema (solo lectura)."),
    ("alertas_atender", "Atender alertas", "Alertas", "Resolver, reabrir y documentar alertas y coincidencias."),
    ("reportes", "Reportes", "Reportes", "Generar, consultar y descargar reportes PDF y Excel."),
    ("padrones_ver", "Consultar padrones", "Padrones", "Ver el padrón de empleados y proveedores."),
    ("riesgo_ver", "Consultar riesgo", "Riesgo", "Ver el análisis de riesgo de los comprobantes."),
    ("municipios_ver", "Consultar municipios", "Municipios", "Ver el catálogo de municipios."),
    ("bitacora_ver", "Consultar bitácora", "Bitácora", "Ver la trazabilidad de las operaciones."),
    ("usuarios_admin", "Administrar usuarios", "Administración", "Dar de alta y editar usuarios."),
    ("roles_admin", "Administrar roles y permisos", "Administración", "Crear roles y definir sus permisos."),
    ("procesos", "Procesos del sistema", "Administración", "Ejecutar el análisis de riesgo y la actualización general."),
    ("revalidar", "Revalidar ante el SAT", "Carga", "Reintentar la validación de cargas ante el SAT."),
]

ROLES = {
    "admin": ("Administrador", "Acceso y privilegios totales en todo el sistema.", [p[0] for p in PERMISOS]),
    "auditor": ("Auditor", "Carga archivos XML y ejecuta cruces. Consulta alertas en modo solo lectura.",
                ["cargar", "cruces", "alertas_ver", "padrones_ver", "riesgo_ver", "municipios_ver"]),
    "consulta": ("Director de Auditoría", "Atiende alertas y genera reportes de los municipios que tiene asignados.",
                 ["comprobantes_ver", "cruces", "alertas_ver", "alertas_atender", "reportes",
                  "padrones_ver", "riesgo_ver", "municipios_ver", "bitacora_ver"]),
}


def upgrade() -> None:
    op.create_table(
        'permisos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('clave', sa.String(length=40), nullable=False),
        sa.Column('nombre', sa.String(length=120), nullable=False),
        sa.Column('modulo', sa.String(length=60), nullable=False),
        sa.Column('descripcion', sa.String(length=300), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('clave'),
    )
    op.create_index(op.f('ix_permisos_clave'), 'permisos', ['clave'], unique=False)

    op.create_table(
        'roles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('clave', sa.String(length=30), nullable=False),
        sa.Column('nombre', sa.String(length=120), nullable=False),
        sa.Column('descripcion', sa.String(length=300), nullable=True),
        sa.Column('es_sistema', sa.Boolean(), nullable=False),
        sa.Column('creado_en', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('clave'),
    )
    op.create_index(op.f('ix_roles_clave'), 'roles', ['clave'], unique=False)

    op.create_table(
        'roles_permisos',
        sa.Column('rol_id', sa.Integer(), nullable=False),
        sa.Column('permiso_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['permiso_id'], ['permisos.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['rol_id'], ['roles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('rol_id', 'permiso_id'),
    )

    op.create_table(
        'usuarios_municipios',
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('municipio_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['municipio_id'], ['municipios.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('usuario_id', 'municipio_id'),
    )

    with op.batch_alter_table('usuarios') as batch:
        batch.alter_column('rol', existing_type=sa.String(length=10), type_=sa.String(length=30), existing_nullable=False)
        batch.add_column(sa.Column('rol_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_usuarios_rol_id', 'roles', ['rol_id'], ['id'])

    with op.batch_alter_table('reportes_generados') as batch:
        batch.add_column(sa.Column('municipios_ids', sa.String(length=300), nullable=True))

    conexion = op.get_bind()
    for c, n, m, d in PERMISOS:
        conexion.execute(sa.text(
            "INSERT INTO permisos (clave, nombre, modulo, descripcion) VALUES (:clave, :nombre, :modulo, :descripcion)"),
            {"clave": c, "nombre": n, "modulo": m, "descripcion": d})
    for c, (n, d, _) in ROLES.items():
        conexion.execute(sa.text(
            "INSERT INTO roles (clave, nombre, descripcion, es_sistema, creado_en) "
            "VALUES (:clave, :nombre, :descripcion, :es_sistema, CURRENT_TIMESTAMP)"),
            {"clave": c, "nombre": n, "descripcion": d, "es_sistema": True})
    for clave, (_, _, permisos) in ROLES.items():
        for permiso in permisos:
            conexion.execute(sa.text(
                "INSERT INTO roles_permisos (rol_id, permiso_id) "
                "SELECT r.id, p.id FROM roles r, permisos p WHERE r.clave = :rol AND p.clave = :permiso"),
                {"rol": clave, "permiso": permiso})
    # Los usuarios existentes conservan su perfil.
    conexion.execute(sa.text(
        "UPDATE usuarios SET rol_id = (SELECT id FROM roles WHERE roles.clave = usuarios.rol)"))
    # Los reportes ya generados quedan ligados a su municipio (o a todos).
    conexion.execute(sa.text(
        "UPDATE reportes_generados SET municipios_ids = ',' || municipio_id || ',' WHERE municipio_id IS NOT NULL"))


def downgrade() -> None:
    with op.batch_alter_table('reportes_generados') as batch:
        batch.drop_column('municipios_ids')
    with op.batch_alter_table('usuarios') as batch:
        batch.drop_constraint('fk_usuarios_rol_id', type_='foreignkey')
        batch.drop_column('rol_id')
        batch.alter_column('rol', existing_type=sa.String(length=30), type_=sa.String(length=10), existing_nullable=False)
    op.drop_table('usuarios_municipios')
    op.drop_table('roles_permisos')
    op.drop_index(op.f('ix_roles_clave'), table_name='roles')
    op.drop_table('roles')
    op.drop_index(op.f('ix_permisos_clave'), table_name='permisos')
    op.drop_table('permisos')
