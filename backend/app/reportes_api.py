from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .bitacora import registrar
from .config import settings
from .database import get_db
from .deps import ip_cliente, usuario_actual
from .models import ReporteGenerado, Usuario
from .reportes import ReporteError, generar, nombre_descarga

router = APIRouter(prefix="/api/reportes")
TIPOS_MIME = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


class ReporteIn(BaseModel):
    tipo: str  # semanal | mensual | municipio
    formato: str = "pdf"  # pdf | xlsx
    municipio_id: int | None = None
    desde: date | None = None
    hasta: date | None = None


def _salida(r: ReporteGenerado, quien: str | None) -> dict:
    return {"id": r.id, "tipo": r.tipo, "formato": r.formato, "periodo_inicio": r.periodo_inicio, "periodo_fin": r.periodo_fin,
            "municipio_id": r.municipio_id, "municipios": r.municipios, "total_validaciones": r.total_validaciones,
            "total_alertas": r.total_alertas, "tamano": r.tamano, "generado_por": quien, "creado_en": r.creado_en}


@router.post("", status_code=201)
def crear_reporte(datos: ReporteIn, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(usuario_actual)):
    """RF-28 a RF-30. Lo pueden generar los tres perfiles (el de consulta es el Director de Auditoría)."""
    try:
        r = generar(db, usuario, datos.tipo, datos.formato, datos.municipio_id, datos.desde, datos.hasta)
    except ReporteError as exc:
        raise HTTPException(422, str(exc))
    registrar(db, usuario, "Generación de reporte", "reportes",
              f"{r.tipo} {r.formato.upper()} · {r.municipios} · {r.periodo_inicio} a {r.periodo_fin}", ip=ip_cliente(request))
    return _salida(r, usuario.nombre)


@router.get("")
def listar_reportes(municipio_id: int | None = None, tipo: str | None = None, skip: int = 0, limit: int = 25,
                    db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    """RF-31: consulta de los reportes generados."""
    q = select(ReporteGenerado, Usuario.nombre).outerjoin(Usuario, Usuario.id == ReporteGenerado.generado_por)
    if municipio_id:
        q = q.where(ReporteGenerado.municipio_id == municipio_id)
    if tipo:
        q = q.where(ReporteGenerado.tipo == tipo)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    filas = db.execute(q.order_by(ReporteGenerado.id.desc()).offset(max(skip, 0)).limit(max(1, min(limit, 100)))).all()
    return {"total": total, "items": [_salida(r, nombre) for r, nombre in filas]}


@router.get("/{reporte_id}/descargar")
def descargar(reporte_id: int, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(usuario_actual)):
    r = db.get(ReporteGenerado, reporte_id)
    if not r:
        raise HTTPException(404, "El reporte no existe")
    ruta = Path(settings.reportes_dir) / r.archivo
    if not ruta.is_file():
        raise HTTPException(410, "El archivo de este reporte ya no está disponible. Genera uno nuevo.")
    registrar(db, usuario, "Descarga de reporte", "reportes", f"#{r.id} {r.municipios}", ip=ip_cliente(request))
    return FileResponse(ruta, media_type=TIPOS_MIME[r.formato], filename=nombre_descarga(r),
                        headers={"Cache-Control": "no-store"})
