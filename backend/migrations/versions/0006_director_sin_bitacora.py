"""el Director de Auditoría deja de consultar la bitácora

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-08 18:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # La trazabilidad queda exclusivamente en manos del administrador.
    op.get_bind().execute(sa.text(
        "DELETE FROM roles_permisos WHERE rol_id = (SELECT id FROM roles WHERE clave = 'consulta') "
        "AND permiso_id = (SELECT id FROM permisos WHERE clave = 'bitacora_ver')"))


def downgrade() -> None:
    op.get_bind().execute(sa.text(
        "INSERT INTO roles_permisos (rol_id, permiso_id) "
        "SELECT r.id, p.id FROM roles r, permisos p WHERE r.clave = 'consulta' AND p.clave = 'bitacora_ver'"))
