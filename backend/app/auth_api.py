import math
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .bitacora import registrar
from .deps import ROLES, ip_cliente, requiere_admin, usuario_actual
from .models import IntentoLogin, Usuario
from .security import crear_token, hash_password, verify_password

router = APIRouter(prefix="/api")
publico = APIRouter(prefix="/api/auth")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 8
MAX_PASSWORD = 128


def _salida(u: Usuario) -> dict:
    return {"id": u.id, "nombre": u.nombre, "email": u.email, "rol": u.rol, "activo": u.activo}


def _validar_password(p: str):
    if len(p) < MIN_PASSWORD:
        raise HTTPException(422, f"La contraseña debe tener al menos {MIN_PASSWORD} caracteres.")
    if len(p) > MAX_PASSWORD:
        raise HTTPException(422, f"La contraseña no puede pasar de {MAX_PASSWORD} caracteres.")


class LoginIn(BaseModel):
    email: str = Field(max_length=160)
    password: str = Field(max_length=256)


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _revisar_bloqueo(db: Session, email: str, ip: str):
    """Bloquea temporalmente tras demasiados intentos fallidos (por correo + IP, y por IP en general)."""
    desde = _ahora() - timedelta(minutes=settings.login_ventana_min)
    recientes = IntentoLogin.creado_en >= desde
    por_par = db.scalar(select(func.count()).where(recientes, IntentoLogin.email == email, IntentoLogin.ip == ip)) or 0
    por_ip = db.scalar(select(func.count()).where(recientes, IntentoLogin.ip == ip)) or 0
    if por_par >= settings.login_max_intentos or por_ip >= settings.login_max_por_ip:
        filtro = (IntentoLogin.email == email, IntentoLogin.ip == ip) if por_par >= settings.login_max_intentos else (IntentoLogin.ip == ip,)
        primero = db.scalar(select(func.min(IntentoLogin.creado_en)).where(recientes, *filtro))
        faltan = max(1, math.ceil(((primero + timedelta(minutes=settings.login_ventana_min)) - _ahora()).total_seconds() / 60)) if primero else settings.login_ventana_min
        registrar(db, None, "Inicio de sesión bloqueado por demasiados intentos", "seguridad", resultado="denegado",
                  ip=ip, email=email[:160])
        raise HTTPException(429, f"Demasiados intentos fallidos. Intenta de nuevo en {faltan} minutos.",
                            headers={"Retry-After": str(faltan * 60)})


@publico.post("/login")
def login(datos: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = datos.email.strip().lower()
    ip = (request.client.host if request.client else "desconocida")[:45]
    _revisar_bloqueo(db, email, ip)
    u = db.scalar(select(Usuario).where(Usuario.email == email))
    # Mismo mensaje y mismo trabajo de hash si el usuario no existe, para no revelar qué correos están registrados
    valido = verify_password(datos.password, u.password_hash if u else "scrypt$16384$8$1$AAAAAAAAAAAAAAAAAAAAAA==$AAAA")
    if not u or not valido or not u.activo:
        db.add(IntentoLogin(email=email, ip=ip, creado_en=_ahora()))
        db.commit()
        registrar(db, None, "Inicio de sesión fallido", "seguridad", resultado="denegado", ip=ip, email=email[:160])
        raise HTTPException(401, "Correo o contraseña incorrectos.")
    db.execute(delete(IntentoLogin).where(IntentoLogin.email == email, IntentoLogin.ip == ip))
    db.commit()
    registrar(db, u, "Inicio de sesión", "seguridad", ip=ip)
    return {"token": crear_token(u.id, u.rol), "usuario": _salida(u)}


@router.get("/auth/me")
def me(u: Usuario = Depends(usuario_actual)):
    return _salida(u)


@router.post("/auth/logout")
def logout(request: Request, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    registrar(db, u, "Cierre de sesión", "seguridad", ip=ip_cliente(request))
    return {"ok": True}


class CambioPassword(BaseModel):
    actual: str = Field(max_length=256)
    nueva: str = Field(max_length=256)


@router.post("/auth/cambiar-password")
def cambiar_password(datos: CambioPassword, request: Request, u: Usuario = Depends(usuario_actual),
                     db: Session = Depends(get_db)):
    if not verify_password(datos.actual, u.password_hash):
        raise HTTPException(400, "La contraseña actual no es correcta.")
    _validar_password(datos.nueva)
    u.password_hash = hash_password(datos.nueva)
    db.commit()
    registrar(db, u, "Cambio de contraseña", "seguridad", ip=ip_cliente(request))
    return {"ok": True}


# --------------------------------------------------- Administración de usuarios
class UsuarioIn(BaseModel):
    nombre: str
    email: str
    rol: str = "auditor"
    password: str


class UsuarioPatch(BaseModel):
    nombre: str | None = None
    rol: str | None = None
    activo: bool | None = None
    password: str | None = None


@router.get("/usuarios")
def listar(db: Session = Depends(get_db), _: Usuario = Depends(requiere_admin)):
    return [_salida(u) for u in db.scalars(select(Usuario).order_by(Usuario.nombre))]


@router.post("/usuarios", status_code=201)
def crear(datos: UsuarioIn, request: Request, db: Session = Depends(get_db), admin: Usuario = Depends(requiere_admin)):
    email = datos.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "El correo no es válido.")
    if datos.rol not in ROLES:
        raise HTTPException(422, f"El rol debe ser uno de {ROLES}.")
    _validar_password(datos.password)
    if db.scalar(select(Usuario.id).where(Usuario.email == email)):
        raise HTTPException(409, "Ya existe un usuario con ese correo.")
    u = Usuario(nombre=datos.nombre.strip(), email=email, rol=datos.rol, password_hash=hash_password(datos.password))
    db.add(u)
    db.commit()
    registrar(db, admin, "Alta de usuario", "usuarios", f"{u.email} ({u.rol})", ip=ip_cliente(request))
    return _salida(u)


@router.patch("/usuarios/{usuario_id}")
def actualizar(usuario_id: int, datos: UsuarioPatch, request: Request, db: Session = Depends(get_db),
               admin: Usuario = Depends(requiere_admin)):
    u = db.get(Usuario, usuario_id)
    if not u:
        raise HTTPException(404, "El usuario no existe.")
    if u.id == admin.id and (datos.activo is False or (datos.rol and datos.rol != "admin")):
        raise HTTPException(400, "No puedes desactivarte ni quitarte el rol de administrador a ti mismo.")
    if datos.rol is not None:
        if datos.rol not in ROLES:
            raise HTTPException(422, f"El rol debe ser uno de {ROLES}.")
        u.rol = datos.rol
    if datos.nombre is not None:
        u.nombre = datos.nombre.strip()
    if datos.activo is not None:
        u.activo = datos.activo
    if datos.password:
        _validar_password(datos.password)
        u.password_hash = hash_password(datos.password)
    db.commit()
    cambios = [k for k, v in datos.model_dump().items() if v not in (None, "")]
    registrar(db, admin, "Actualización de usuario", "usuarios", f"{u.email}: {', '.join(cambios)}", ip=ip_cliente(request))
    return _salida(u)
