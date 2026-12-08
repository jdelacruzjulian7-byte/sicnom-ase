"""Catálogo de permisos y roles del sistema (PROC-08).

Los roles de sistema son tres (administrador, auditor y Director de Auditoría), pero el
administrador puede crear roles adicionales y elegir sus permisos. El rol «admin» siempre
tiene acceso total y no puede perder ese privilegio.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Permiso, Rol, Usuario

# (clave, nombre, módulo, descripción)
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

TODOS = tuple(p[0] for p in PERMISOS)

ROLES_SISTEMA = {
    "admin": {
        "nombre": "Administrador",
        "descripcion": "Acceso y privilegios totales en todo el sistema.",
        "permisos": TODOS,
    },
    "auditor": {
        "nombre": "Auditor",
        "descripcion": "Carga archivos XML y ejecuta cruces. Consulta alertas en modo solo lectura.",
        "permisos": ("cargar", "cruces", "alertas_ver", "padrones_ver", "riesgo_ver", "municipios_ver"),
    },
    "consulta": {
        "nombre": "Director de Auditoría",
        "descripcion": "Atiende alertas y genera reportes de los municipios que tiene asignados.",
        "permisos": ("comprobantes_ver", "cruces", "alertas_ver", "alertas_atender", "reportes",
                     "padrones_ver", "riesgo_ver", "municipios_ver", "bitacora_ver"),
    },
}


def sembrar_roles(db: Session) -> None:
    """Crea el catálogo de permisos y los tres roles de sistema si faltan, y los mantiene al día."""
    existentes = {p.clave: p for p in db.scalars(select(Permiso))}
    for clave, nombre, modulo, descripcion in PERMISOS:
        p = existentes.get(clave)
        if p is None:
            db.add(Permiso(clave=clave, nombre=nombre, modulo=modulo, descripcion=descripcion))
        else:
            p.nombre, p.modulo, p.descripcion = nombre, modulo, descripcion
    db.flush()
    por_clave = {p.clave: p for p in db.scalars(select(Permiso))}

    roles = {r.clave: r for r in db.scalars(select(Rol))}
    for clave, datos in ROLES_SISTEMA.items():
        rol = roles.get(clave)
        if rol is None:
            rol = Rol(clave=clave, es_sistema=True)
            db.add(rol)
            roles[clave] = rol
        rol.nombre, rol.descripcion, rol.es_sistema = datos["nombre"], datos["descripcion"], True
        # El rol admin conserva todos los permisos; los demás se alinean con su definición de sistema
        # solo la primera vez (después el administrador puede ajustarlos desde la interfaz).
        if rol.id is None or clave == "admin":
            rol.permisos = [por_clave[p] for p in datos["permisos"]]
    db.flush()

    # Vincula a los usuarios existentes con su rol por clave.
    for u in db.scalars(select(Usuario).where(Usuario.rol_id.is_(None))):
        u.rol_id = roles[u.rol].id if u.rol in roles else None
    db.commit()


def permisos_de(db: Session, usuario: Usuario) -> set[str]:
    """Permisos efectivos del usuario. El administrador siempre tiene todos."""
    if usuario.rol == "admin":
        return set(TODOS)
    rol = usuario.rol_ref or db.scalar(select(Rol).where(Rol.clave == usuario.rol))
    return {p.clave for p in rol.permisos} if rol else set()


def tiene_permiso(db: Session, usuario: Usuario, clave: str) -> bool:
    return usuario.rol == "admin" or clave in permisos_de(db, usuario)


def rol_por_clave(db: Session, clave: str) -> Rol | None:
    return db.scalar(select(Rol).where(Rol.clave == clave))
