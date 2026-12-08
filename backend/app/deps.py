import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .bitacora import registrar
from .database import get_db
from .models import Usuario, usuarios_municipios
from .roles import tiene_permiso
from .security import decodificar_token

_bearer = HTTPBearer(auto_error=False)
_NO_AUTH = {"WWW-Authenticate": "Bearer"}

# Roles de sistema; los roles adicionales se administran desde la base de datos.
ROLES = ("admin", "auditor", "consulta")
# Perfiles que ven información de todos los municipios. El resto solo ve sus municipios asignados.
SIN_RESTRICCION = ("admin", "auditor")


def ip_cliente(request: Request) -> str:
    return request.client.host if request.client else "desconocida"


def usuario_actual(cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
                   db: Session = Depends(get_db)) -> Usuario:
    if cred is None:
        raise HTTPException(401, "Inicia sesión para continuar.", headers=_NO_AUTH)
    try:
        datos = decodificar_token(cred.credentials)
        usuario = db.get(Usuario, int(datos["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Tu sesión expiró. Inicia sesión de nuevo.", headers=_NO_AUTH)
    if usuario is None or not usuario.activo:
        raise HTTPException(401, "Tu usuario ya no tiene acceso.", headers=_NO_AUTH)
    return usuario


def requiere_rol(*permitidos: str):
    """Dependencia que solo deja pasar a los perfiles indicados. El administrador siempre pasa."""
    def dependencia(request: Request, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)) -> Usuario:
        if usuario.rol != "admin" and usuario.rol not in permitidos:
            registrar(db, usuario, "Acceso denegado", "seguridad", f"{request.method} {request.url.path}",
                      resultado="denegado", ip=ip_cliente(request))
            raise HTTPException(403, "Tu perfil no tiene permiso para esta acción.")
        return usuario
    return dependencia


def requiere_permiso(*claves: str):
    """Exige uno de los permisos indicados. El administrador siempre tiene acceso total."""
    def dependencia(request: Request, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)) -> Usuario:
        if usuario.rol == "admin" or any(tiene_permiso(db, usuario, c) for c in claves):
            return usuario
        registrar(db, usuario, "Acceso denegado", "seguridad", f"{request.method} {request.url.path}",
                  resultado="denegado", ip=ip_cliente(request))
        raise HTTPException(403, "Tu perfil no tiene permiso para esta acción.")
    return dependencia


def municipios_permitidos(db: Session, usuario: Usuario) -> list[int] | None:
    """Devuelve None para los perfiles con alcance total; en otro caso, los municipios asignados."""
    if usuario.rol in SIN_RESTRICCION:
        return None
    return list(db.scalars(select(usuarios_municipios.c.municipio_id)
                           .where(usuarios_municipios.c.usuario_id == usuario.id)))


def exigir_municipio(db: Session, usuario: Usuario, municipio_id: int | None) -> None:
    permitidos = municipios_permitidos(db, usuario)
    if permitidos is not None and (municipio_id is None or municipio_id not in permitidos):
        raise HTTPException(403, "Ese municipio no está asignado a tu perfil.")


requiere_admin = requiere_rol("admin")
escribe = requiere_permiso("cargar")  # compatibilidad: cargar comprobantes
