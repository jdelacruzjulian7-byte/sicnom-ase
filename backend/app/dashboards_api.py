"""Datos de los tres paneles de inicio. Cada panel solo lo puede pedir su propio perfil (el servidor lo exige)."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from .alertas import TIPOS as TIPOS_ALERTA
from .config import settings
from .database import get_db
from .deps import municipios_permitidos, requiere_rol
from .models import (Alerta, AnalisisRiesgo, Bitacora, Carga, Cfdi, Cruce, Empleado, Municipio, Proveedor,
                     ReporteGenerado, Usuario, XmlRechazado)
from .padrones import INVALIDOS

router = APIRouter(prefix="/api/dashboard")
SIN_RESPUESTA = ("pendiente", "error_consulta")
REGIONES = ("Acapulco", "Centro", "Costa Chica", "Costa Grande", "Montaña", "Norte", "Tierra Caliente")


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _n(db: Session, consulta) -> int:
    return db.scalar(consulta) or 0


def _eventos(filas):
    return [{"fecha": b.creado_en, "accion": b.accion, "modulo": b.modulo, "detalle": b.detalle, "resultado": b.resultado,
             "usuario": nombre or b.usuario_email or "Sistema", "ip": b.ip} for b, nombre in filas]


def _cruces_recientes(db: Session, limite: int) -> list[dict]:
    nombres = {m.id: m.nombre for m in db.scalars(select(Municipio))}
    filas = db.scalars(select(Cruce).where(Cruce.estatus == "pendiente").order_by(Cruce.periodo.desc(), Cruce.id.desc()).limit(limite))
    return [{"id": c.id, "tipo": c.tipo, "rfc": c.rfc, "periodo": c.periodo or None, "monto": c.monto,
             "municipios": ", ".join(nombres.get(int(i), i) for i in c.municipios_ids.split(",") if i)} for c in filas]


# ------------------------------------------------------------------ Administrador
@router.get("/admin")
def panel_administrador(db: Session = Depends(get_db), _: Usuario = Depends(requiere_rol("admin"))):
    """Estado y control del sistema: usuarios, catálogo, validaciones atoradas, rechazados y seguridad."""
    ahora = _ahora()
    roles = dict(db.execute(select(Usuario.rol, func.count()).where(Usuario.activo.is_(True)).group_by(Usuario.rol)).all())
    estatus = dict(db.execute(select(Cfdi.estatus_sat, func.count()).group_by(Cfdi.estatus_sat)).all())

    incompletas = db.execute(
        select(Carga, Municipio.nombre, func.count(Cfdi.id))
        .join(Cfdi, Cfdi.carga_id == Carga.id).join(Municipio, Municipio.id == Carga.municipio_id)
        .where(Cfdi.estatus_sat.in_(SIN_RESPUESTA)).group_by(Carga.id, Municipio.nombre)
        .order_by(Carga.id.desc()).limit(5)).all()

    seguridad = db.execute(select(Bitacora, Usuario.nombre).outerjoin(Usuario, Usuario.id == Bitacora.usuario_id)
                           .where(Bitacora.resultado == "denegado").order_by(Bitacora.id.desc()).limit(5)).all()
    actividad = db.execute(select(Bitacora, Usuario.nombre).outerjoin(Usuario, Usuario.id == Bitacora.usuario_id)
                           .where(Bitacora.resultado == "ok").order_by(Bitacora.id.desc()).limit(8)).all()
    ultimo = db.scalar(select(ReporteGenerado).order_by(ReporteGenerado.id.desc()).limit(1))

    return {
        "sat_simulado": settings.sat_simulado,
        "usuarios": {"admin": roles.get("admin", 0), "auditor": roles.get("auditor", 0), "consulta": roles.get("consulta", 0),
                     "inactivos": _n(db, select(func.count()).select_from(Usuario).where(Usuario.activo.is_(False)))},
        "municipios": {
            "total": _n(db, select(func.count()).select_from(Municipio)),
            "con_informacion": _n(db, select(func.count(func.distinct(Cfdi.municipio_id)))),
            "sin_rfc": _n(db, select(func.count()).select_from(Municipio).where(Municipio.rfc.is_(None))),
            "sin_clave": _n(db, select(func.count()).select_from(Municipio).where(Municipio.clave_inegi.is_(None))),
            "inactivos": _n(db, select(func.count()).select_from(Municipio).where(Municipio.estatus != "activo")),
        },
        "comprobantes": {"total": sum(estatus.values()), "por_estatus": estatus},
        "padrones": {"empleados": _n(db, select(func.count()).select_from(Empleado)),
                     "proveedores": _n(db, select(func.count()).select_from(Proveedor))},
        "validacion": {
            "sin_respuesta": _n(db, select(func.count()).select_from(Cfdi).where(Cfdi.estatus_sat.in_(SIN_RESPUESTA))),
            "cargas_incompletas": [{"id": c.id, "municipio": nombre, "creada_en": c.creada_en, "pendientes": n} for c, nombre, n in incompletas],
        },
        "rechazados": {
            "estructura_total": _n(db, select(func.count()).select_from(XmlRechazado).where(XmlRechazado.causa == "estructura")),
            "estructura_7d": _n(db, select(func.count()).select_from(XmlRechazado).where(
                XmlRechazado.causa == "estructura", XmlRechazado.creado_en >= ahora - timedelta(days=7))),
        },
        "seguridad": {
            "denegados_24h": _n(db, select(func.count()).select_from(Bitacora).where(
                Bitacora.resultado == "denegado", Bitacora.creado_en >= ahora - timedelta(hours=24))),
            "ultimos": _eventos(seguridad),
        },
        "actividad": _eventos(actividad),
        "ultimo_reporte": None if ultimo is None else {"id": ultimo.id, "tipo": ultimo.tipo, "formato": ultimo.formato,
                                                       "municipios": ultimo.municipios, "creado_en": ultimo.creado_en},
    }


# ---------------------------------------------------------------------- Auditor
@router.get("/auditor")
def panel_auditor(db: Session = Depends(get_db), yo: Usuario = Depends(requiere_rol("auditor"))):
    """Bandeja de trabajo: lo que hay que revisar, y las acciones que el auditor ejecuta."""
    inicio_dia = datetime.combine(_ahora().date(), datetime.min.time())
    por_tipo = dict(db.execute(select(Alerta.tipo, func.count()).where(Alerta.estatus == "pendiente").group_by(Alerta.tipo)).all())
    recientes = db.execute(select(Alerta, Municipio.nombre).outerjoin(Municipio, Municipio.id == Alerta.municipio_id)
                           .where(Alerta.estatus == "pendiente").order_by(Alerta.creada_en.desc(), Alerta.id.desc()).limit(8)).all()
    niveles = dict(db.execute(select(AnalisisRiesgo.nivel, func.count()).group_by(AnalisisRiesgo.nivel)).all())
    total_cfdis = _n(db, select(func.count()).select_from(Cfdi))
    cargas = db.execute(
        select(Carga, Municipio.nombre, func.count(Cfdi.id).filter(Cfdi.estatus_sat.in_(SIN_RESPUESTA)))
        .join(Municipio, Municipio.id == Carga.municipio_id).outerjoin(Cfdi, Cfdi.carga_id == Carga.id)
        .group_by(Carga.id, Municipio.nombre).order_by(Carga.id.desc()).limit(6)).all()
    mias = db.scalars(select(Bitacora).where(Bitacora.usuario_id == yo.id, Bitacora.resultado == "ok")
                      .order_by(Bitacora.id.desc()).limit(5)).all()

    return {
        "nombre": yo.nombre,
        "alertas": {"pendientes": sum(por_tipo.values()), "por_tipo": por_tipo,
                    "recientes": [{"id": a.id, "tipo": a.tipo, "tipo_texto": TIPOS_ALERTA.get(a.tipo, a.tipo), "descripcion": a.descripcion,
                                   "municipio": nombre, "creada_en": a.creada_en, "cfdi_id": a.cfdi_id} for a, nombre in recientes]},
        "cruces": {"pendientes": _n(db, select(func.count()).select_from(Cruce).where(Cruce.estatus == "pendiente")),
                   "recientes": _cruces_recientes(db, 5)},
        "riesgo": {"alto": niveles.get("alto", 0), "medio": niveles.get("medio", 0),
                   "alto_pendiente": por_tipo.get("riesgo_ia", 0), "sin_analizar": max(0, total_cfdis - sum(niveles.values()))},
        "cargas_recientes": [{"id": c.id, "municipio": nombre, "tipo": c.tipo, "creada_en": c.creada_en, "total_archivos": c.total_archivos,
                              "procesados": c.procesados, "rechazados": c.duplicados + c.con_error, "pendientes_sat": pend}
                             for c, nombre, pend in cargas],
        "mi_actividad": {"hoy": _n(db, select(func.count()).select_from(Bitacora).where(
            Bitacora.usuario_id == yo.id, Bitacora.resultado == "ok", Bitacora.creado_en >= inicio_dia)),
            "ultimas": [{"fecha": b.creado_en, "accion": b.accion, "detalle": b.detalle} for b in mias]},
    }


# ---------------------------------------------------------- Director de Auditoría
@router.get("/director")
def panel_director(db: Session = Depends(get_db), yo: Usuario = Depends(requiere_rol("consulta"))):
    """Vista ejecutiva del Director: solo la información de los municipios que tiene asignados."""
    permitidos = municipios_permitidos(db, yo)

    def qcfdi(*columnas):
        consulta = select(*columnas)
        return consulta if permitidos is None else consulta.where(Cfdi.municipio_id.in_(permitidos))

    def qalerta(*columnas):
        consulta = select(*columnas)
        return consulta if permitidos is None else consulta.where(Alerta.municipio_id.in_(permitidos))

    def qmunicipio(*columnas):
        consulta = select(*columnas)
        return consulta if permitidos is None else consulta.where(Municipio.id.in_(permitidos))

    def qcarga(*columnas):
        consulta = select(*columnas)
        return consulta if permitidos is None else consulta.where(Carga.municipio_id.in_(permitidos))

    def qreporte():
        consulta = select(ReporteGenerado, Usuario.nombre).outerjoin(Usuario, Usuario.id == ReporteGenerado.generado_por)
        if permitidos is not None:
            if not permitidos:
                return consulta.where(False)
            from sqlalchemy import or_
            consulta = consulta.where(or_(ReporteGenerado.municipio_id.in_(permitidos),
                                          *[ReporteGenerado.municipios_ids.like(f"%,{i},%") for i in permitidos]))
        return consulta

    def qcruces():
        consulta = select(Cruce)
        if permitidos is not None:
            if not permitidos:
                return consulta.where(False)
            from sqlalchemy import or_
            consulta = consulta.where(or_(*[Cruce.municipios_ids.like(f"%,{i},%") for i in permitidos]))
        return consulta

    no_vigente = case((Cfdi.estatus_sat.in_(INVALIDOS), 1), else_=0)
    total, monto, no_vig = db.execute(qcfdi(func.count(), func.coalesce(func.sum(Cfdi.total), 0),
                                            func.coalesce(func.sum(no_vigente), 0))).one()
    con_info = _n(db, qcfdi(func.count(func.distinct(Cfdi.municipio_id))))
    pct = lambda parte, todo: round(100 * parte / todo, 1) if todo else 0.0

    # Por región (todas las regiones aparecen, aunque no tengan información)
    reg = {r: {"region": r, "municipios": 0, "municipios_con_informacion": 0, "comprobantes": 0, "monto": 0.0, "no_vigentes": 0,
               "riesgo_alto": 0, "riesgo_medio": 0} for r in REGIONES}
    for region, n in db.execute(qmunicipio(Municipio.region, func.count()).group_by(Municipio.region)).all():
        if region in reg:
            reg[region]["municipios"] = n
    for region, n, comp, m, nv in db.execute(
            qcfdi(Municipio.region, func.count(func.distinct(Cfdi.municipio_id)), func.count(Cfdi.id),
                  func.coalesce(func.sum(Cfdi.total), 0), func.coalesce(func.sum(no_vigente), 0))
            .join(Municipio, Municipio.id == Cfdi.municipio_id).group_by(Municipio.region)).all():
        if region in reg:
            reg[region].update(municipios_con_informacion=n, comprobantes=comp, monto=float(m), no_vigentes=int(nv))
    riesgo_municipio = defaultdict(lambda: {"alto": 0, "medio": 0})
    for mid, region, nivel, n in db.execute(
            qcfdi(Cfdi.municipio_id, Municipio.region, AnalisisRiesgo.nivel, func.count())
            .join(Cfdi, Cfdi.id == AnalisisRiesgo.cfdi_id).join(Municipio, Municipio.id == Cfdi.municipio_id)
            .where(AnalisisRiesgo.nivel.in_(("alto", "medio")))
            .group_by(Cfdi.municipio_id, Municipio.region, AnalisisRiesgo.nivel)).all():
        riesgo_municipio[mid][nivel] += n
        if region in reg:
            reg[region]["riesgo_alto" if nivel == "alto" else "riesgo_medio"] += n
    for r in reg.values():
        r["pct_no_vigentes"] = pct(r["no_vigentes"], r["comprobantes"])

    # Municipios que más requieren atención (solo los asignados)
    nombres = {m.id: (m.nombre, m.region) for m in db.scalars(qmunicipio(Municipio))}
    comprobantes_mun = dict(db.execute(qcfdi(Cfdi.municipio_id, func.count()).group_by(Cfdi.municipio_id)).all())
    top = sorted(riesgo_municipio.items(), key=lambda kv: (-kv[1]["alto"], -kv[1]["medio"]))[:8]

    # Comprobantes recibidos por mes (fecha de carga), últimos 6 meses
    por_mes = defaultdict(int)
    for creada, procesados in db.execute(qcarga(Carga.creada_en, Carga.procesados)).all():
        por_mes[creada.strftime("%Y-%m")] += procesados
    hoy = _ahora()
    meses = []
    for i in range(5, -1, -1):
        y, m = divmod(hoy.year * 12 + hoy.month - 1 - i, 12)
        meses.append(f"{y:04d}-{m + 1:02d}")

    alertas = dict(db.execute(qalerta(Alerta.tipo, func.count()).where(Alerta.estatus == "pendiente")
                              .group_by(Alerta.tipo)).all())
    reportes = db.execute(qreporte().order_by(ReporteGenerado.id.desc()).limit(5)).all()
    cruces_pendientes = _n(db, select(func.count()).select_from(qcruces().where(Cruce.estatus == "pendiente").subquery()))
    return {
        "kpis": {"comprobantes": total, "monto_total": float(monto), "pct_no_vigentes": pct(no_vig, total),
                 "pct_vigentes": pct(total - no_vig, total) if total else 0.0,
                 "alertas_pendientes": sum(alertas.values()),
                 "cruces_pendientes": cruces_pendientes,
                 "riesgo_alto": _n(db, qcfdi(func.count()).select_from(AnalisisRiesgo)
                                   .join(Cfdi, Cfdi.id == AnalisisRiesgo.cfdi_id).where(AnalisisRiesgo.nivel == "alto")),
                 "municipios_con_informacion": con_info,
                 "municipios_total": _n(db, qmunicipio(func.count()).select_from(Municipio))},
        "municipios_asignados": [{"id": m.id, "nombre": m.nombre, "region": m.region}
                                 for m in db.scalars(qmunicipio(Municipio).order_by(Municipio.nombre))],
        "por_region": list(reg.values()),
        "municipios_atencion": [{"municipio": nombres[mid][0], "region": nombres[mid][1], "riesgo_alto": v["alto"], "riesgo_medio": v["medio"],
                                 "comprobantes": comprobantes_mun.get(mid, 0)} for mid, v in top if mid in nombres],
        "alertas_por_tipo": {t: {"texto": TIPOS_ALERTA.get(t, t), "pendientes": n} for t, n in alertas.items()},
        "por_mes": [{"mes": m, "comprobantes": por_mes.get(m, 0)} for m in meses],
        "reportes_recientes": [{"id": r.id, "tipo": r.tipo, "formato": r.formato, "municipios": r.municipios, "periodo_inicio": r.periodo_inicio,
                                "periodo_fin": r.periodo_fin, "creado_en": r.creado_en, "generado_por": nombre} for r, nombre in reportes],
    }
