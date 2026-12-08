import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .bitacora import registrar
from .database import get_db
from .models import Usuario
from .security import decodificar_token

_bearer = HTTPBearer(auto_error=False)
_NO_AUTH = {"WWW-Authenticate": "Bearer"}

# Perfiles del sistema (PROC-08): administrador, auditor y consulta (Director de Auditoría).
ROLES = ("admin", "auditor", "consulta")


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
    """Dependencia que solo deja pasar a los perfiles indicados. Los rechazos quedan en la bitácora
    para que el administrador los vea (PROC-08, paso 5)."""
    def dependencia(request: Request, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)) -> Usuario:
        if usuario.rol not in permitidos:
            registrar(db, usuario, "Acceso denegado", "seguridad", f"{request.method} {request.url.path}",
                      resultado="denegado", ip=ip_cliente(request))
            raise HTTPException(403, "Tu perfil no tiene permiso para esta acción.")
        return usuario
    return dependencia


requiere_admin = requiere_rol("admin")
escribe = requiere_rol("admin", "auditor")  # cargar, analizar, revisar: el perfil consulta es de solo lectura
