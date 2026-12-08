from datetime import datetime, timezone

from celery import Celery
from sqlalchemy import select

from .bitacora import registrar
from .config import settings
from .database import SessionLocal
from .models import Carga, Cfdi, ValidacionSat
from .procesos import actualizar_todo
from .sat_service import SatError, consultar_estatus

# Sin almacén de resultados: nadie consulta lo que devuelve la tarea (el avance queda en la base de datos) y, si Redis
# no responde, publicar la tarea debe fallar rápido para que la carga de XML no se quede esperando.
celery_app = Celery("sicnom", broker=settings.redis_url)
celery_app.conf.update(task_ignore_result=True, broker_connection_timeout=2,
                       broker_transport_options={"socket_connect_timeout": 2, "socket_timeout": 2})
PENDIENTES = ["pendiente", "error_consulta"]


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def validar_cfdis(db, cfdis) -> dict:
    """PROC-03: consulta al SAT cada CFDI y guarda el resultado (historial en validaciones_sat y último estatus en cfdis)."""
    resumen = {"validados": 0, "errores": 0}
    for i, c in enumerate(cfdis, 1):
        try:
            estado, codigo, detalle = consultar_estatus(c.rfc_emisor, c.rfc_receptor, c.total, c.uuid)
            resumen["validados"] += 1
        except SatError as exc:
            estado, codigo, detalle = "error_consulta", None, str(exc)[:300]
            resumen["errores"] += 1
        ahora = _ahora()
        c.estatus_sat, c.estatus_sat_detalle, c.validado_en = estado, detalle, ahora
        db.add(ValidacionSat(cfdi_id=c.id, estatus=estado, codigo_respuesta=codigo, detalle=detalle, fecha_consulta=ahora))
        if i % 50 == 0:
            db.commit()
    db.commit()
    return resumen


def validar_carga_directo(db, carga_id: int) -> dict:
    """Valida una carga sin pasar por la cola (útil si Redis no está disponible) y actualiza padrones, cruces y alertas."""
    carga = db.get(Carga, carga_id)
    cfdis = db.scalars(select(Cfdi).where(Cfdi.carga_id == carga_id, Cfdi.estatus_sat.in_(PENDIENTES))).all()
    resumen = validar_cfdis(db, cfdis)
    if carga:
        carga.estado = "validada" if resumen["errores"] == 0 else "recibida"
        db.commit()
        resumen["proceso"] = actualizar_todo(db, carga.municipio_id)
    return resumen


@celery_app.task(name="validar_carga", bind=True)
def validar_carga(self, carga_id: int) -> dict:
    """RF-09 a RF-12: valida en segundo plano. Si el SAT no responde se reintenta solo, con espera creciente."""
    with SessionLocal() as db:
        resumen = validar_carga_directo(db, carga_id)
        registrar(db, None, f"Validación ante el SAT de la carga #{carga_id}", "validación SAT",
                  f"{resumen['validados']} validados, {resumen['errores']} sin respuesta")
    if resumen["errores"] and self.request.retries < settings.sat_reintentos:
        raise self.retry(countdown=60 * 2 ** self.request.retries, max_retries=settings.sat_reintentos)
    return resumen
