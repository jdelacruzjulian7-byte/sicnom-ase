import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import distinct, func, insert, or_, select
from sqlalchemy.orm import Session

from .cfdi_parser import CfdiError, parse_cfdi
from .riesgo import RFC_RE
from .config import settings
from .database import get_db
from .alertas import generar_alertas
from .bitacora import registrar
from .deps import (exigir_municipio, ip_cliente, municipios_permitidos, requiere_admin, requiere_permiso,
                   usuario_actual)
from .padrones import reconstruir_padron
from .procesos import actualizar_todo
from .models import (Alerta, AnalisisRiesgo, Carga, Cfdi, Empleado, Municipio, Proveedor, Usuario, ValidacionSat,
                     XmlRechazado)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

TIPOS = ("nomina", "proveedor")
TIPOS_TXT = {"nomina": "nómina", "proveedor": "proveedores"}


# ---------------------------------------------------------------- Municipios (RF-01 a RF-03)
REGIONES = ("Acapulco", "Centro", "Costa Chica", "Costa Grande", "Montaña", "Norte", "Tierra Caliente")


class MunicipioIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    rfc: str | None = None
    clave_inegi: str | None = Field(default=None, max_length=10)
    region: str | None = None
    estatus: str = "activo"


def _salida_municipio(m: Municipio) -> dict:
    return {"id": m.id, "nombre": m.nombre, "rfc": m.rfc, "clave_inegi": m.clave_inegi, "region": m.region,
            "estatus": m.estatus}


def _validar_municipio(db: Session, datos: MunicipioIn, propio_id: int | None = None) -> dict:
    nombre = datos.nombre.strip()
    rfc = (datos.rfc or "").strip().upper() or None
    clave = (datos.clave_inegi or "").strip() or None
    if rfc and not RFC_RE.match(rfc):
        raise HTTPException(422, "El RFC no tiene un formato válido")
    if clave and not clave.isdigit():
        raise HTTPException(422, "La clave INEGI solo lleva dígitos (por ejemplo 12029)")
    if datos.region and datos.region not in REGIONES:
        raise HTTPException(422, f"La región debe ser una de: {', '.join(REGIONES)}")
    if datos.estatus not in ("activo", "inactivo"):
        raise HTTPException(422, "El estatus debe ser activo o inactivo")
    if db.scalar(select(Municipio.id).where(Municipio.nombre == nombre, Municipio.id != (propio_id or 0))):
        raise HTTPException(409, "Ya existe un municipio con ese nombre")
    if clave and db.scalar(select(Municipio.id).where(Municipio.clave_inegi == clave, Municipio.id != (propio_id or 0))):
        raise HTTPException(409, "Ya existe un municipio con esa clave INEGI")
    return {"nombre": nombre, "rfc": rfc, "clave_inegi": clave, "region": datos.region or None, "estatus": datos.estatus}


@router.post("/municipios", status_code=201)
def crear_municipio(datos: MunicipioIn, request: Request, db: Session = Depends(get_db),
                    usuario: Usuario = Depends(requiere_admin)):
    m = Municipio(**_validar_municipio(db, datos))
    db.add(m)
    db.commit()
    registrar(db, usuario, "Alta de municipio", "municipios", m.nombre, ip=ip_cliente(request))
    return _salida_municipio(m)


@router.put("/municipios/{municipio_id}")
def editar_municipio(municipio_id: int, datos: MunicipioIn, request: Request, db: Session = Depends(get_db),
                     usuario: Usuario = Depends(requiere_admin)):
    m = db.get(Municipio, municipio_id)
    if not m:
        raise HTTPException(404, "El municipio no existe")
    for campo, valor in _validar_municipio(db, datos, municipio_id).items():
        setattr(m, campo, valor)
    db.commit()
    registrar(db, usuario, "Actualización de municipio", "municipios", m.nombre, ip=ip_cliente(request))
    return _salida_municipio(m)


@router.get("/municipios")
def listar_municipios(solo_activos: bool = False, db: Session = Depends(get_db),
                      usuario: Usuario = Depends(usuario_actual)):
    q = select(Municipio).order_by(Municipio.nombre)
    if solo_activos:
        q = q.where(Municipio.estatus == "activo")
    permitidos = municipios_permitidos(db, usuario)
    if permitidos is not None:
        q = q.where(Municipio.id.in_(permitidos))
    return [_salida_municipio(m) for m in db.scalars(q).all()]


# -------------------------------------------------------------------- Cargas
def _encolar_validacion(carga_id: int) -> bool:
    try:
        from .tasks import validar_carga
        validar_carga.apply_async(args=[carga_id], retry=False)
        return True
    except Exception as exc:  # Redis caído: la carga no se pierde, se revalida después
        log.warning("No se pudo encolar la validación SAT: %s", exc)
        return False


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _consultar_existentes(db: Session, uuids: list[str]) -> set[str]:
    existentes = set()
    for i in range(0, len(uuids), 500):
        existentes.update(db.scalars(select(Cfdi.uuid).where(Cfdi.uuid.in_(uuids[i:i + 500]))))
    return existentes


def _resumen_carga(carga: Carga, en_curso: bool, en_cola: bool, errores: list | None = None) -> dict:
    errores = errores or []
    return {
        "carga_id": carga.id,
        "total_archivos": carga.total_archivos,
        "procesados": carga.procesados,
        "duplicados": carga.duplicados,
        "con_error": carga.con_error,
        "en_curso": en_curso,
        "validacion_sat_en_cola": en_cola,
        "errores_total": len(errores),
        "errores": [{"archivo": n, "motivo": m} for n, _, m, _ in errores[:200]],   # el resto queda en «XML rechazados»
    }


def _cerrar_carga(db: Session, carga: Carga, mun: Municipio, usuario: Usuario, request: Request) -> bool:
    """Último paso de una carga: actualiza padrones y alertas, deja la bitácora y encola la validación ante el SAT."""
    reconstruir_padron(db, carga.municipio_id)
    generar_alertas(db)
    registrar(db, usuario, "Carga de XML", "carga y validación",
              f"Carga #{carga.id} de {mun.nombre} ({TIPOS_TXT[carga.tipo]}): {carga.total_archivos} archivos, {carga.procesados} guardados, "
              f"{carga.duplicados} duplicados, {carga.con_error} rechazados", ip=ip_cliente(request))
    return carga.procesados > 0 and _encolar_validacion(carga.id)


@router.post("/cargas", status_code=201)
def crear_carga(
    request: Request,
    municipio_id: int = Form(...),
    tipo: str = Form(...),
    archivos: list[UploadFile] = File(...),
    carga_id: int | None = Form(None),
    continua: bool = Form(False),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requiere_permiso("cargar")),
):
    """PROC-02: recibe los XML, los analiza, guarda los válidos y deja los rechazados para que el administrador
    verifique su estructura. Los padrones se actualizan en seguida; el SAT se consulta en segundo plano.

    Carpetas grandes: la interfaz las manda en varios envíos pequeños. El primero crea la carga; los siguientes traen su
    `carga_id`. Mientras `continua` sea verdadero solo se guardan los archivos; en el último envío (`continua` falso)
    se actualizan los padrones y las alertas y se encola la validación ante el SAT de toda la carga."""
    if tipo not in TIPOS:
        raise HTTPException(422, f"tipo debe ser uno de {TIPOS}")
    exigir_municipio(db, usuario, municipio_id)
    mun = db.get(Municipio, municipio_id)
    if not mun:
        raise HTTPException(404, "El municipio no existe")
    if mun.estatus != "activo":
        raise HTTPException(409, "El municipio está inactivo; actívalo en el catálogo para cargar comprobantes.")
    if len(archivos) > settings.max_archivos_carga:
        raise HTTPException(413, f"Máximo {settings.max_archivos_carga} archivos por carga. Divide el lote en varias cargas.")

    if carga_id is None:
        carga = Carga(municipio_id=municipio_id, tipo=tipo, total_archivos=len(archivos))
        db.add(carga)
        db.flush()
    else:
        carga = db.get(Carga, carga_id)
        if not carga:
            raise HTTPException(404, "La carga indicada no existe")
        if carga.municipio_id != municipio_id or carga.tipo != tipo:
            raise HTTPException(409, "La carga indicada es de otro municipio o de otro tipo de comprobantes")
        carga.total_archivos += len(archivos)

    validos, rechazados, vistos, acumulado = [], [], set(), 0
    for archivo in archivos:
        contenido = archivo.file.read(settings.max_xml_bytes + 1)
        acumulado += len(contenido)
        if acumulado > settings.max_carga_bytes:
            raise HTTPException(413, "El lote pesa demasiado. Divide los archivos en varias cargas.")
        nombre = (archivo.filename or "sin_nombre")[:255]
        try:
            if len(contenido) > settings.max_xml_bytes:
                raise CfdiError(f"El archivo pesa más de {settings.max_xml_bytes // 1_000_000} MB")
            d = parse_cfdi(contenido)
            if tipo == "nomina" and not d["es_nomina"]:
                raise CfdiError("El CFDI no tiene complemento de nómina")
        except CfdiError as exc:
            rechazados.append((nombre, "estructura", str(exc), contenido))
            continue
        if d["uuid"] in vistos:
            rechazados.append((nombre, "duplicado", f"UUID duplicado en el mismo lote: {d['uuid']}", contenido))
            continue
        vistos.add(d["uuid"])
        d.pop("es_nomina")
        validos.append((nombre, contenido, d))

    ya_existen = _consultar_existentes(db, [d["uuid"] for _, _, d in validos])
    filas = []
    for nombre, contenido, d in validos:
        if d["uuid"] in ya_existen:
            rechazados.append((nombre, "duplicado", f"UUID duplicado: {d['uuid']}", contenido))
        else:
            filas.append({"carga_id": carga.id, "municipio_id": municipio_id, "tipo": tipo,
                          "xml": contenido.decode("utf-8", errors="replace"), "estatus_sat": "pendiente", **d})
    for i in range(0, len(filas), 500):
        db.execute(insert(Cfdi), filas[i:i + 500])
    ahora = _ahora()
    for nombre, causa, motivo, contenido in rechazados:
        db.add(XmlRechazado(carga_id=carga.id, municipio_id=municipio_id, archivo=nombre, causa=causa, motivo=motivo[:300],
                            contenido=contenido[:200_000].decode("utf-8", errors="replace"), creado_en=ahora))
    carga.procesados += len(filas)
    carga.duplicados += sum(1 for r in rechazados if r[1] == "duplicado")
    carga.con_error += sum(1 for r in rechazados if r[1] == "estructura")
    db.commit()

    en_cola = False if continua else _cerrar_carga(db, carga, mun, usuario, request)
    return _resumen_carga(carga, continua, en_cola, rechazados)


@router.post("/cargas/{carga_id}/finalizar")
def finalizar_carga(carga_id: int, request: Request, db: Session = Depends(get_db),
                    usuario: Usuario = Depends(requiere_permiso("cargar"))):
    """Cierra una carga que se envió por lotes (por ejemplo, si se canceló a la mitad): procesa lo que ya se guardó."""
    carga = db.get(Carga, carga_id)
    if not carga:
        raise HTTPException(404, "La carga no existe")
    mun = db.get(Municipio, carga.municipio_id)
    return _resumen_carga(carga, False, _cerrar_carga(db, carga, mun, usuario, request))


@router.get("/cargas")
def listar_cargas(municipio_id: int | None = None, skip: int = 0, limit: int = 25, db: Session = Depends(get_db),
                  usuario: Usuario = Depends(usuario_actual)):
    """RF-08: consulta de los lotes cargados, con filtro por municipio."""
    q = select(Carga)
    if municipio_id:
        q = q.where(Carga.municipio_id == municipio_id)
    permitidos = municipios_permitidos(db, usuario)
    if permitidos is not None:
        q = q.where(Carga.municipio_id.in_(permitidos))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    filas = db.scalars(q.order_by(Carga.id.desc()).offset(skip).limit(min(limit, 100))).all()
    return {"total": total, "items": [
        {"id": c.id, "municipio": c.municipio.nombre, "municipio_id": c.municipio_id, "tipo": c.tipo, "creada_en": c.creada_en,
         "total_archivos": c.total_archivos, "procesados": c.procesados, "duplicados": c.duplicados,
         "con_error": c.con_error, "estado": c.estado} for c in filas]}


@router.post("/cargas/{carga_id}/revalidar")
def revalidar(carga_id: int, request: Request, directo: bool = False, db: Session = Depends(get_db),
              usuario: Usuario = Depends(requiere_permiso("revalidar"))):
    """RF-12: el administrador reintenta la validación ante el SAT (por la cola, o directo si no hay cola)."""
    if not db.get(Carga, carga_id):
        raise HTTPException(404, "La carga no existe")
    registrar(db, usuario, "Reintento de validación SAT", "carga y validación",
              f"Carga #{carga_id}{' (directo)' if directo else ''}", ip=ip_cliente(request))
    if directo:
        from .tasks import validar_carga_directo
        return {"validacion_sat_en_cola": False, **validar_carga_directo(db, carga_id)}
    return {"validacion_sat_en_cola": _encolar_validacion(carga_id)}


# -------------------------------------------------------- XML rechazados (RF-07)
@router.get("/rechazados")
def listar_rechazados(municipio_id: int | None = None, carga_id: int | None = None, causa: str | None = None,
                      skip: int = 0, limit: int = 25, db: Session = Depends(get_db),
                      usuario: Usuario = Depends(usuario_actual)):
    q = select(XmlRechazado, Municipio.nombre).join(Municipio, Municipio.id == XmlRechazado.municipio_id)
    if municipio_id:
        q = q.where(XmlRechazado.municipio_id == municipio_id)
    permitidos = municipios_permitidos(db, usuario)
    if permitidos is not None:
        q = q.where(XmlRechazado.municipio_id.in_(permitidos))
    if carga_id:
        q = q.where(XmlRechazado.carga_id == carga_id)
    if causa:
        q = q.where(XmlRechazado.causa == causa)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    filas = db.execute(q.order_by(XmlRechazado.id.desc()).offset(skip).limit(min(limit, 100))).all()
    return {"total": total, "items": [
        {"id": r.id, "carga_id": r.carga_id, "municipio": nombre, "archivo": r.archivo, "causa": r.causa,
         "motivo": r.motivo, "creado_en": r.creado_en} for r, nombre in filas]}


@router.get("/rechazados/{rechazo_id}", dependencies=[Depends(requiere_admin)])
def ver_rechazado(rechazo_id: int, db: Session = Depends(get_db)):
    """El administrador revisa el contenido del XML rechazado para verificar su estructura."""
    r = db.get(XmlRechazado, rechazo_id)
    if not r:
        raise HTTPException(404, "El registro no existe")
    return {"id": r.id, "archivo": r.archivo, "causa": r.causa, "motivo": r.motivo, "contenido": r.contenido}


# --------------------------------------------------------------------- CFDIs (RF-08, RF-11)
@router.get("/cfdis")
def listar_cfdis(municipio_id: int | None = None, tipo: str | None = None, estatus_sat: str | None = None,
                 q: str | None = None, skip: int = 0, limit: int = 50, db: Session = Depends(get_db),
                 usuario: Usuario = Depends(usuario_actual)):
    consulta = select(Cfdi).order_by(Cfdi.id.desc()).offset(skip).limit(min(limit, 200))
    if municipio_id:
        consulta = consulta.where(Cfdi.municipio_id == municipio_id)
    permitidos = municipios_permitidos(db, usuario)
    if permitidos is not None:
        consulta = consulta.where(Cfdi.municipio_id.in_(permitidos))
    if tipo:
        consulta = consulta.where(Cfdi.tipo == tipo)
    if estatus_sat:
        consulta = consulta.where(Cfdi.estatus_sat == estatus_sat)
    if q and q.strip():
        t = q.strip().upper()
        consulta = consulta.where(or_(Cfdi.uuid == t, Cfdi.rfc_emisor == t, Cfdi.rfc_receptor == t))
    return [{"id": c.id, "uuid": c.uuid, "municipio_id": c.municipio_id, "tipo": c.tipo,
             "fecha": c.fecha, "rfc_emisor": c.rfc_emisor, "rfc_receptor": c.rfc_receptor,
             "total": c.total, "estatus_sat": c.estatus_sat}
            for c in db.scalars(consulta).all()]


@router.get("/cfdis/{cfdi_id}")
def detalle_cfdi(cfdi_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(usuario_actual)):
    """Detalle del comprobante: datos, historial de validaciones ante el SAT, riesgo y variables que lo originaron."""
    c = db.get(Cfdi, cfdi_id)
    if not c:
        raise HTTPException(404, "El comprobante no existe")
    exigir_municipio(db, usuario, c.municipio_id)
    a = db.get(AnalisisRiesgo, cfdi_id)
    alerta = db.scalar(select(Alerta).where(Alerta.clave == f"riesgo:{cfdi_id}"))
    historial = db.scalars(select(ValidacionSat).where(ValidacionSat.cfdi_id == cfdi_id)
                           .order_by(ValidacionSat.id.desc()).limit(20)).all()
    mun = db.get(Municipio, c.municipio_id)
    return {
        "id": c.id, "uuid": c.uuid, "tipo": c.tipo, "version": c.version, "tipo_comprobante": c.tipo_comprobante,
        "fecha": c.fecha, "serie": c.serie, "folio": c.folio, "moneda": c.moneda, "subtotal": c.subtotal, "total": c.total,
        "municipio_id": c.municipio_id, "municipio": mun.nombre if mun else None, "concepto": c.concepto,
        "rfc_emisor": c.rfc_emisor, "nombre_emisor": c.nombre_emisor, "rfc_receptor": c.rfc_receptor,
        "nombre_receptor": c.nombre_receptor, "curp_receptor": c.curp_receptor, "num_empleado": c.num_empleado,
        "fecha_inicial_pago": c.fecha_inicial_pago, "fecha_final_pago": c.fecha_final_pago, "periodo": c.periodo,
        "total_percepciones": c.total_percepciones, "total_deducciones": c.total_deducciones,
        "estatus_sat": c.estatus_sat, "estatus_sat_detalle": c.estatus_sat_detalle, "validado_en": c.validado_en,
        "validaciones": [{"id": v.id, "estatus": v.estatus, "codigo_respuesta": v.codigo_respuesta, "detalle": v.detalle,
                          "fecha_consulta": v.fecha_consulta} for v in historial],
        "riesgo": None if a is None else {"score": a.score, "nivel": a.nivel, "motivos": json.loads(a.motivos),
                                          "alerta_id": alerta.id if alerta else None,
                                          "alerta_estatus": alerta.estatus if alerta else None},
    }


@router.get("/cfdis/{cfdi_id}/xml")
def xml_cfdi(cfdi_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(usuario_actual)):
    c = db.get(Cfdi, cfdi_id)
    if not c:
        raise HTTPException(404, "El comprobante no existe")
    exigir_municipio(db, usuario, c.municipio_id)
    return Response(content=c.xml, media_type="application/xml",
                    headers={"Content-Disposition": f'attachment; filename="{c.uuid}.xml"'})


# ------------------------------------------------------------------- Resumen y procesos
@router.get("/resumen")
def resumen(db: Session = Depends(get_db), usuario: Usuario = Depends(usuario_actual)):
    permitidos = municipios_permitidos(db, usuario)
    q_estatus = select(Cfdi.estatus_sat, func.count()).group_by(Cfdi.estatus_sat)
    q_tipo = select(Cfdi.tipo, func.count()).group_by(Cfdi.tipo)
    q_mun = select(func.count(Municipio.id))
    q_con = select(func.count(distinct(Cfdi.municipio_id)))
    q_emp = select(func.count()).select_from(Empleado)
    q_prov = select(func.count()).select_from(Proveedor)
    if permitidos is not None:
        q_estatus = q_estatus.where(Cfdi.municipio_id.in_(permitidos))
        q_tipo = q_tipo.where(Cfdi.municipio_id.in_(permitidos))
        q_mun = q_mun.where(Municipio.id.in_(permitidos))
        q_con = q_con.where(Cfdi.municipio_id.in_(permitidos))
        q_emp = q_emp.where(Empleado.municipio_id.in_(permitidos))
        q_prov = q_prov.where(Proveedor.municipio_id.in_(permitidos))
    por_estatus = dict(db.execute(q_estatus).all())
    por_tipo = dict(db.execute(q_tipo).all())
    return {
        "total_cfdis": sum(por_estatus.values()),
        "por_estatus": por_estatus,
        "por_tipo": por_tipo,
        "municipios_registrados": db.scalar(q_mun) or 0,
        "municipios_con_cargas": db.scalar(q_con) or 0,
        "sat_simulado": settings.sat_simulado,
        "empleados": db.scalar(q_emp) or 0,
        "proveedores": db.scalar(q_prov) or 0,
    }


@router.post("/procesos/actualizar")
def actualizar(request: Request, municipio_id: int | None = None, db: Session = Depends(get_db),
               usuario: Usuario = Depends(requiere_permiso("procesos"))):
    """Recalcula padrones, cruces de RFC, análisis de riesgo y alertas (todo el estado o un municipio)."""
    if municipio_id and not db.get(Municipio, municipio_id):
        raise HTTPException(404, "El municipio no existe")
    resultado = actualizar_todo(db, municipio_id)
    registrar(db, usuario, "Actualización de padrones, cruces, riesgo y alertas", "cruces",
              f"{resultado['cruces']['nuevos']} coincidencias nuevas, {resultado['alertas']['nuevas']} alertas nuevas",
              ip=ip_cliente(request))
    return resultado
