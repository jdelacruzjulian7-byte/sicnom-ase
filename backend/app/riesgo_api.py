import json

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .alertas import generar_alertas
from .bitacora import registrar
from .deps import ip_cliente, municipios_permitidos, requiere_admin, requiere_permiso, usuario_actual
from .models import Alerta, AnalisisRiesgo, Cfdi, Rfc69B, Usuario
from .riesgo import analizar, importar_69b

router = APIRouter(prefix="/api/riesgo")


@router.post("/analizar")
def ejecutar_analisis(request: Request, municipio_id: int | None = None, db: Session = Depends(get_db),
                      usuario: Usuario = Depends(requiere_permiso("procesos"))):
    """RF-21: calcula el indicador de riesgo y genera las alertas de riesgo alto (RF-25)."""
    resultado = analizar(db, municipio_id)
    alertas = generar_alertas(db)
    registrar(db, usuario, "Análisis de riesgo (IA)", "riesgo IA",
              f"{resultado['analizados']} comprobantes: {resultado['alto']} alto, {resultado['medio']} medio",
              ip=ip_cliente(request))
    return {**resultado, "alertas_nuevas": alertas["nuevas"]}


@router.get("/resumen")
def resumen(db: Session = Depends(get_db), usuario: Usuario = Depends(requiere_permiso("riesgo_ver"))):
    consulta = select(AnalisisRiesgo.nivel, func.count())
    permitidos = municipios_permitidos(db, usuario)
    if permitidos is not None:
        consulta = consulta.join(Cfdi, Cfdi.id == AnalisisRiesgo.cfdi_id).where(Cfdi.municipio_id.in_(permitidos))
    por_nivel = dict(db.execute(consulta.group_by(AnalisisRiesgo.nivel)).all())
    return {
        "alto": por_nivel.get("alto", 0),
        "medio": por_nivel.get("medio", 0),
        "bajo": por_nivel.get("bajo", 0),
        "lista_69b_cargada": db.scalar(select(func.count()).select_from(Rfc69B)) or 0,
    }


@router.get("/cfdis")
def listar(nivel: str | None = None, municipio_id: int | None = None,
           skip: int = 0, limit: int = 25, db: Session = Depends(get_db),
           usuario: Usuario = Depends(requiere_permiso("riesgo_ver"))):
    q = (select(AnalisisRiesgo, Cfdi)
         .join(Cfdi, Cfdi.id == AnalisisRiesgo.cfdi_id)
         .order_by(AnalisisRiesgo.score.desc(), Cfdi.id.desc())
         .offset(skip).limit(min(limit, 200)))
    if nivel:
        q = q.where(AnalisisRiesgo.nivel == nivel)
    if municipio_id:
        q = q.where(Cfdi.municipio_id == municipio_id)
    permitidos = municipios_permitidos(db, usuario)
    if permitidos is not None:
        q = q.where(Cfdi.municipio_id.in_(permitidos))
    filas = db.execute(q).all()
    alertas = {al.clave: al for al in db.scalars(select(Alerta).where(
        Alerta.clave.in_([f"riesgo:{c.id}" for _, c in filas])))} if filas else {}
    return [{"cfdi_id": c.id, "uuid": c.uuid, "municipio_id": c.municipio_id, "tipo": c.tipo,
             "rfc_emisor": c.rfc_emisor, "rfc_receptor": c.rfc_receptor, "total": c.total,
             "estatus_sat": c.estatus_sat, "score": a.score, "nivel": a.nivel,
             "motivos": json.loads(a.motivos),
             "alerta_id": alertas[f"riesgo:{c.id}"].id if f"riesgo:{c.id}" in alertas else None,
             "alerta_estatus": alertas[f"riesgo:{c.id}"].estatus if f"riesgo:{c.id}" in alertas else None}
            for a, c in filas]


@router.post("/lista-69b", dependencies=[Depends(requiere_admin)])
def cargar_lista_69b(request: Request, archivo: UploadFile = File(...), db: Session = Depends(get_db),
                     usuario: Usuario = Depends(requiere_admin)):
    contenido = archivo.file.read(settings.max_csv_bytes + 1)
    if len(contenido) > settings.max_csv_bytes:
        raise HTTPException(413, "El archivo es demasiado grande.")
    try:
        resultado = importar_69b(db, contenido)
        registrar(db, usuario, "Carga de la lista 69-B del SAT", "riesgo IA", f"{resultado['total']} RFC", ip=ip_cliente(request))
        return resultado
    except ValueError as exc:
        raise HTTPException(422, str(exc))
