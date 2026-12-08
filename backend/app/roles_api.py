"""Administración de roles y permisos (solo administrador)."""
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .bitacora import registrar
from .database import get_db
from .deps import ip_cliente, requiere_admin
from .models import Permiso, Rol, Usuario
from .roles import PERMISOS, tiene_permiso

router = APIRouter(prefix="/api")
CLAVE_RE = re.compile(r"^[a-z][a-z0-9_]{2,29}$")


def _validar_permisos(db: Session, claves: list[str]) -> list[Permiso]:
    validos = {p.clave: p for p in db.scalars(select(Permiso))}
    desconocidos = [c for c in claves if c not in validos]
    if desconocidos:
        raise HTTPException(422, f"Permisos desconocidos: {', '.join(desconocidos)}.")
    return [validos[c] for c in dict.fromkeys(claves)]


def _salida(db: Session, r: Rol) -> dict:
    usuarios = db.scalar(select(func.count()).select_from(Usuario).where(Usuario.rol == r.clave)) or 0
    return {"id": r.id, "clave": r.clave, "nombre": r.nombre, "descripcion": r.descripcion,
            "es_sistema": r.es_sistema, "protegido": r.clave == "admin",
            "permisos": sorted(p.clave for p in r.permisos), "usuarios": usuarios}


class RolIn(BaseModel):
    clave: str = Field(min_length=3, max_length=30)
    nombre: str = Field(min_length=2, max_length=120)
    descripcion: str | None = Field(default=None, max_length=300)
    permisos: list[str] = Field(default_factory=list)


class RolPatch(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=120)
    descripcion: str | None = Field(default=None, max_length=300)
    permisos: list[str] | None = None


@router.get("/permisos", dependencies=[Depends(requiere_admin)])
def listar_permisos(db: Session = Depends(get_db)):
    return [{"clave": p.clave, "nombre": p.nombre, "modulo": p.modulo, "descripcion": p.descripcion}
            for p in db.scalars(select(Permiso).order_by(Permiso.modulo, Permiso.nombre))]


@router.get("/roles", dependencies=[Depends(requiere_admin)])
def listar_roles(db: Session = Depends(get_db)):
    return [_salida(db, r) for r in db.scalars(select(Rol).order_by(Rol.es_sistema.desc(), Rol.nombre))]


@router.post("/roles", status_code=201)
def crear_rol(datos: RolIn, request: Request, db: Session = Depends(get_db), admin: Usuario = Depends(requiere_admin)):
    clave = datos.clave.strip().lower()
    if not CLAVE_RE.match(clave):
        raise HTTPException(422, "La clave debe iniciar con letra y usar solo minúsculas, números o guion bajo.")
    if clave == "admin":
        raise HTTPException(409, "La clave «admin» está reservada.")
    if db.scalar(select(Rol.id).where(Rol.clave == clave)):
        raise HTTPException(409, "Ya existe un rol con esa clave.")
    permisos = _validar_permisos(db, datos.permisos)
    rol = Rol(clave=clave, nombre=datos.nombre.strip(), descripcion=datos.descripcion, es_sistema=False, permisos=permisos)
    db.add(rol)
    db.commit()
    registrar(db, admin, "Alta de rol", "roles", f"{rol.clave}: {', '.join(p.clave for p in permisos)}", ip=ip_cliente(request))
    return _salida(db, rol)


@router.patch("/roles/{rol_id}")
def actualizar_rol(rol_id: int, datos: RolPatch, request: Request, db: Session = Depends(get_db),
                   admin: Usuario = Depends(requiere_admin)):
    rol = db.get(Rol, rol_id)
    if not rol:
        raise HTTPException(404, "El rol no existe.")
    if rol.clave == "admin" and datos.permisos is not None:
        raise HTTPException(400, "El rol administrador siempre conserva todos los permisos.")
    if datos.nombre is not None:
        rol.nombre = datos.nombre.strip()
    if datos.descripcion is not None:
        rol.descripcion = datos.descripcion
    if datos.permisos is not None:
        rol.permisos = _validar_permisos(db, datos.permisos)
    db.commit()
    registrar(db, admin, "Actualización de rol", "roles", f"{rol.clave}: {', '.join(p.clave for p in rol.permisos)}",
              ip=ip_cliente(request))
    return _salida(db, rol)


@router.delete("/roles/{rol_id}", status_code=204)
def eliminar_rol(rol_id: int, request: Request, db: Session = Depends(get_db), admin: Usuario = Depends(requiere_admin)):
    rol = db.get(Rol, rol_id)
    if not rol:
        raise HTTPException(404, "El rol no existe.")
    if rol.es_sistema or rol.clave == "admin":
        raise HTTPException(400, "Los roles del sistema no se pueden eliminar.")
    en_uso = db.scalar(select(func.count()).select_from(Usuario).where(Usuario.rol == rol.clave)) or 0
    if en_uso:
        raise HTTPException(409, "El rol tiene usuarios asignados; cámbiales el rol antes de eliminarlo.")
    db.delete(rol)
    db.commit()
    registrar(db, admin, "Baja de rol", "roles", rol.clave, ip=ip_cliente(request))


__all__ = ["router", "PERMISOS", "tiene_permiso"]
