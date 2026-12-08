"""Endpoints de padrones (RF-13 a RF-16), cruces (RF-17 a RF-20), alertas (RF-25 a RF-27) y bitácora (RF-35, RF-36)."""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .alertas import TIPOS as TIPOS_ALERTA
from .alertas import generar_alertas
from .bitacora import registrar
from .cruces import ejecutar_cruces
from .database import get_db
from .deps import (ip_cliente, municipios_permitidos, requiere_admin, requiere_permiso, requiere_rol,
                   usuario_actual)
from .models import Alerta, Bitacora, Cruce, Empleado, Municipio, Proveedor, Usuario
from .padrones import reconstruir_padron, reconstruir_todos

router = APIRouter(prefix="/api")


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _pagina(db: Session, consulta, skip: int, limit: int):
    total = db.scalar(select(func.count()).select_from(consulta.order_by(None).subquery()))
    return total, db.execute(consulta.offset(max(skip, 0)).limit(max(1, min(limit, 200)))).all()


def _buscar(columnas, texto: str | None):
    if not texto or not texto.strip():
        return None
    t = f"%{texto.strip().upper()}%"
    return or_(*[func.upper(c).like(t) for c in columnas])


def _filtrar_municipios(consulta, columna, permitidos: list[int] | None):
    if permitidos is None:
        return consulta
    return consulta.where(columna.in_(permitidos))


def _filtrar_cruces(consulta, permitidos: list[int] | None):
    if permitidos is None:
        return consulta
    if not permitidos:
        return consulta.where(False)
    return consulta.where(or_(*[Cruce.municipios_ids.like(f"%,{i},%") for i in permitidos]))


def _ids_cruce(c: Cruce) -> set[int]:
    return {int(i) for i in c.municipios_ids.split(",") if i}


def _exigir_cruce(db: Session, usuario: Usuario, c: Cruce) -> None:
    permitidos = municipios_permitidos(db, usuario)
    if permitidos is not None and not (_ids_cruce(c) & set(permitidos)):
        raise HTTPException(403, "Esa coincidencia pertenece a municipios que no están asignados a tu perfil.")


# ------------------------------------------------------------------ Padrones
@router.get("/padron/empleados")
def padron_empleados(municipio_id: int | None = None, q: str | None = None, skip: int = 0, limit: int = 25,
                     db: Session = Depends(get_db), usuario: Usuario = Depends(usuario_actual)):
    consulta = (select(Empleado, Municipio.nombre).join(Municipio, Municipio.id == Empleado.municipio_id)
                .order_by(Municipio.nombre, Empleado.nombre, Empleado.rfc))
    if municipio_id:
        consulta = consulta.where(Empleado.municipio_id == municipio_id)
    consulta = _filtrar_municipios(consulta, Empleado.municipio_id, municipios_permitidos(db, usuario))
    filtro = _buscar([Empleado.rfc, Empleado.nombre, Empleado.curp], q)
    if filtro is not None:
        consulta = consulta.where(filtro)
    total, filas = _pagina(db, consulta, skip, limit)
    return {"total": total, "items": [
        {"id": e.id, "municipio_id": e.municipio_id, "municipio": nombre, "rfc": e.rfc, "nombre": e.nombre, "curp": e.curp,
         "num_empleado": e.num_empleado, "periodo": e.periodo, "monto_periodo": e.monto_periodo,
         "total_acumulado": e.total_acumulado, "cfdis": e.cfdis} for e, nombre in filas]}


@router.get("/padron/proveedores")
def padron_proveedores(municipio_id: int | None = None, q: str | None = None, skip: int = 0, limit: int = 25,
                       db: Session = Depends(get_db), usuario: Usuario = Depends(usuario_actual)):
    consulta = (select(Proveedor, Municipio.nombre).join(Municipio, Municipio.id == Proveedor.municipio_id)
                .order_by(Municipio.nombre, Proveedor.razon_social, Proveedor.rfc))
    if municipio_id:
        consulta = consulta.where(Proveedor.municipio_id == municipio_id)
    consulta = _filtrar_municipios(consulta, Proveedor.municipio_id, municipios_permitidos(db, usuario))
    filtro = _buscar([Proveedor.rfc, Proveedor.razon_social], q)
    if filtro is not None:
        consulta = consulta.where(filtro)
    total, filas = _pagina(db, consulta, skip, limit)
    return {"total": total, "items": [
        {"id": p.id, "municipio_id": p.municipio_id, "municipio": nombre, "rfc": p.rfc, "razon_social": p.razon_social,
         "monto_facturado": p.monto_facturado, "cfdis": p.cfdis, "ultimo_concepto": p.ultimo_concepto,
         "ultima_fecha": p.ultima_fecha} for p, nombre in filas]}


@router.post("/padron/reconstruir")
def reconstruir(request: Request, municipio_id: int | None = None, db: Session = Depends(get_db),
                usuario: Usuario = Depends(requiere_admin)):
    resultado = reconstruir_padron(db, municipio_id) if municipio_id else reconstruir_todos(db)
    registrar(db, usuario, "Reconstrucción de padrones", "empleados y proveedores",
              f"{resultado['empleados']} empleados, {resultado['proveedores']} proveedores", ip=ip_cliente(request))
    return resultado


# -------------------------------------------------------------------- Cruces
class Seguimiento(BaseModel):
    estatus: str
    nota: str | None = Field(default=None, max_length=500)


def _nombres(db: Session) -> dict[int, str]:
    return {m.id: m.nombre for m in db.scalars(select(Municipio))}


@router.get("/cruces")
def listar_cruces(tipo: str | None = None, estatus: str | None = None, municipio_id: int | None = None,
                  q: str | None = None, skip: int = 0, limit: int = 25, db: Session = Depends(get_db),
                  usuario: Usuario = Depends(usuario_actual)):
    consulta = _filtrar_cruces(select(Cruce), municipios_permitidos(db, usuario))
    consulta = consulta.order_by(Cruce.estatus.desc(), Cruce.periodo.desc(), Cruce.id.desc())
    if tipo:
        consulta = consulta.where(Cruce.tipo == tipo)
    if estatus:
        consulta = consulta.where(Cruce.estatus == estatus)
    if municipio_id:
        consulta = consulta.where(Cruce.municipios_ids.like(f"%,{int(municipio_id)},%"))
    if q and q.strip():
        consulta = consulta.where(Cruce.rfc == q.strip().upper())
    total, filas = _pagina(db, consulta, skip, limit)
    nombres = _nombres(db)
    return {"total": total, "items": [
        {"id": c.id, "rfc": c.rfc, "tipo": c.tipo, "periodo": c.periodo or None,
         "municipios": ", ".join(nombres.get(int(i), i) for i in c.municipios_ids.split(",") if i),
         "detalle": c.detalle, "monto": c.monto, "estatus": c.estatus, "nota": c.nota, "revisado_en": c.revisado_en}
        for (c,) in filas]}


@router.get("/cruces/resumen")
def resumen_cruces(db: Session = Depends(get_db), usuario: Usuario = Depends(usuario_actual)):
    consulta = _filtrar_cruces(select(Cruce.tipo, Cruce.estatus, func.count()),
                               municipios_permitidos(db, usuario))
    filas = db.execute(consulta.group_by(Cruce.tipo, Cruce.estatus)).all()
    salida = {"pendientes": 0, "revisadas": 0, "municipio_duplicado": 0, "empleado_proveedor": 0}
    for tipo, estatus, n in filas:
        salida["pendientes" if estatus == "pendiente" else "revisadas"] += n
        if estatus == "pendiente":
            salida[tipo] += n
    return salida


@router.post("/cruces/ejecutar")
def ejecutar(request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(requiere_permiso("cruces"))):
    """PROC-05: reconstruye los padrones, ejecuta ambos cruces de RFC y genera las alertas correspondientes."""
    padron = reconstruir_todos(db)
    cruces = ejecutar_cruces(db)
    alertas = generar_alertas(db)
    registrar(db, usuario, "Ejecución de cruces de RFC", "cruces",
              f"{cruces['municipio_duplicado']} entre municipios, {cruces['empleado_proveedor']} empleado-proveedor",
              ip=ip_cliente(request))
    return {"padron": padron, "cruces": cruces, "alertas": alertas}


def _seguimiento(datos: Seguimiento, positivo: str):
    if datos.estatus not in ("pendiente", positivo):
        raise HTTPException(422, f"El estatus debe ser pendiente o {positivo}")


@router.patch("/cruces/{cruce_id}")
def revisar_cruce(cruce_id: int, datos: Seguimiento, request: Request, db: Session = Depends(get_db),
                  usuario: Usuario = Depends(requiere_permiso("alertas_atender"))):
    """El Director de Auditoría resuelve la coincidencia (y se refleja en su alerta)."""
    _seguimiento(datos, "revisado")
    c = db.get(Cruce, cruce_id)
    if not c:
        raise HTTPException(404, "La coincidencia no existe")
    _exigir_cruce(db, usuario, c)
    revisado = datos.estatus == "revisado"
    c.estatus, c.nota = datos.estatus, datos.nota
    c.revisado_por, c.revisado_en = (usuario.id, _ahora()) if revisado else (None, None)
    alerta = db.scalar(select(Alerta).where(Alerta.cruce_id == cruce_id))
    if alerta:
        alerta.estatus = "atendida" if revisado else "pendiente"
        alerta.atendida_por, alerta.atendida_en, alerta.nota = (usuario.id, _ahora(), datos.nota) if revisado else (None, None, None)
    db.commit()
    registrar(db, usuario, "Coincidencia marcada como revisada" if revisado else "Coincidencia reabierta", "cruces",
              f"RFC {c.rfc}", ip=ip_cliente(request))
    return {"id": c.id, "estatus": c.estatus}


# ------------------------------------------------------------------- Alertas
@router.get("/alertas")
def listar_alertas(estatus: str | None = None, tipo: str | None = None, municipio_id: int | None = None,
                   skip: int = 0, limit: int = 25, db: Session = Depends(get_db),
                   usuario: Usuario = Depends(requiere_permiso("alertas_ver"))):
    consulta = (select(Alerta, Municipio.nombre).outerjoin(Municipio, Municipio.id == Alerta.municipio_id)
                .order_by(Alerta.estatus.desc(), Alerta.creada_en.desc(), Alerta.id.desc()))
    consulta = _filtrar_municipios(consulta, Alerta.municipio_id, municipios_permitidos(db, usuario))
    if estatus:
        consulta = consulta.where(Alerta.estatus == estatus)
    if tipo:
        consulta = consulta.where(Alerta.tipo == tipo)
    if municipio_id:
        consulta = consulta.where(Alerta.municipio_id == municipio_id)
    total, filas = _pagina(db, consulta, skip, limit)
    return {"total": total, "items": [
        {"id": a.id, "tipo": a.tipo, "tipo_texto": TIPOS_ALERTA.get(a.tipo, a.tipo), "descripcion": a.descripcion,
         "creada_en": a.creada_en, "municipio_id": a.municipio_id, "municipio": nombre, "estatus": a.estatus,
         "cfdi_id": a.cfdi_id, "cruce_id": a.cruce_id, "nota": a.nota, "atendida_en": a.atendida_en}
        for a, nombre in filas]}


@router.get("/alertas/resumen")
def resumen_alertas(db: Session = Depends(get_db), usuario: Usuario = Depends(requiere_permiso("alertas_ver"))):
    """RF-26: base del aviso al auditor (contador de alertas pendientes que aparece en el menú)."""
    consulta = select(Alerta.tipo, func.count()).where(Alerta.estatus == "pendiente")
    consulta = _filtrar_municipios(consulta, Alerta.municipio_id, municipios_permitidos(db, usuario))
    filas = db.execute(consulta.group_by(Alerta.tipo)).all()
    por_tipo = {t: n for t, n in filas}
    return {"pendientes": sum(por_tipo.values()), "por_tipo": por_tipo}


@router.patch("/alertas/{alerta_id}")
def atender_alerta(alerta_id: int, datos: Seguimiento, request: Request, db: Session = Depends(get_db),
                   usuario: Usuario = Depends(requiere_permiso("alertas_atender"))):
    """RF-24 y seguimiento documentado: el Director marca la alerta como atendida con una nota."""
    _seguimiento(datos, "atendida")
    a = db.get(Alerta, alerta_id)
    if not a:
        raise HTTPException(404, "La alerta no existe")
    if a.municipio_id is not None:
        _filtrar = municipios_permitidos(db, usuario)
        if _filtrar is not None and a.municipio_id not in _filtrar:
            raise HTTPException(403, "Esa alerta pertenece a un municipio que no está asignado a tu perfil.")
    atendida = datos.estatus == "atendida"
    a.estatus, a.nota = datos.estatus, datos.nota
    a.atendida_por, a.atendida_en = (usuario.id, _ahora()) if atendida else (None, None)
    if a.cruce_id:
        c = db.get(Cruce, a.cruce_id)
        if c:
            c.estatus = "revisado" if atendida else "pendiente"
            c.nota = datos.nota
            c.revisado_por, c.revisado_en = (usuario.id, _ahora()) if atendida else (None, None)
    db.commit()
    registrar(db, usuario, "Alerta atendida" if atendida else "Alerta reabierta", "alertas",
              f"#{a.id} {TIPOS_ALERTA.get(a.tipo, a.tipo)}", ip=ip_cliente(request))
    return {"id": a.id, "estatus": a.estatus}


# ------------------------------------------------------------------ Bitácora
@router.get("/bitacora")
def consultar_bitacora(usuario_id: int | None = None, modulo: str | None = None, resultado: str | None = None,
                       desde: date | None = None, hasta: date | None = None, skip: int = 0, limit: int = 25,
                       db: Session = Depends(get_db), yo: Usuario = Depends(requiere_permiso("bitacora_ver"))):
    """RF-35 (por usuario, solo administrador) y RF-36 (por módulo y fecha, administrador y director)."""
    if usuario_id and yo.rol != "admin":
        raise HTTPException(403, "Solo el administrador puede consultar la bitácora por usuario.")
    consulta = (select(Bitacora, Usuario.nombre).outerjoin(Usuario, Usuario.id == Bitacora.usuario_id)
                .order_by(Bitacora.id.desc()))
    if usuario_id:
        consulta = consulta.where(Bitacora.usuario_id == usuario_id)
    if modulo:
        consulta = consulta.where(Bitacora.modulo == modulo)
    if resultado:
        consulta = consulta.where(Bitacora.resultado == resultado)
    if desde:
        consulta = consulta.where(Bitacora.creado_en >= datetime.combine(desde, datetime.min.time()))
    if hasta:
        consulta = consulta.where(Bitacora.creado_en < datetime.combine(hasta + timedelta(days=1), datetime.min.time()))
    total, filas = _pagina(db, consulta, skip, limit)
    return {"total": total, "items": [
        {"id": b.id, "fecha": b.creado_en, "usuario": nombre or b.usuario_email or "Sistema", "email": b.usuario_email,
         "accion": b.accion, "modulo": b.modulo, "detalle": b.detalle, "resultado": b.resultado, "ip": b.ip}
        for b, nombre in filas]}


@router.get("/bitacora/modulos")
def modulos_bitacora(db: Session = Depends(get_db), _: Usuario = Depends(requiere_permiso("bitacora_ver"))):
    return sorted(db.scalars(select(Bitacora.modulo).distinct()))


@router.get("/bitacora/resumen")
def resumen_bitacora(db: Session = Depends(get_db), _: Usuario = Depends(requiere_admin)):
    """PROC-08, paso 5: avisa al administrador de los accesos no autorizados recientes."""
    hace_24h = _ahora() - timedelta(hours=24)
    denegados = db.scalar(select(func.count()).select_from(Bitacora)
                          .where(Bitacora.resultado == "denegado", Bitacora.creado_en >= hace_24h)) or 0
    return {"denegados_24h": denegados}
