"""ART-07: cruce de RFC entre municipios y entre padrones de empleados y proveedores (PROC-05)."""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import delete, distinct, func, select
from sqlalchemy.orm import Session

from .models import Alerta, Cfdi, Cruce, Empleado, Municipio, Proveedor
from .padrones import INVALIDOS

MUNICIPIO_DUPLICADO = "municipio_duplicado"
EMPLEADO_PROVEEDOR = "empleado_proveedor"


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _ids_texto(ids) -> str:
    return "," + ",".join(str(i) for i in sorted(ids)) + ","


def _dinero(v) -> str:
    return f"${float(v or 0):,.2f}"


def _cruce_municipios(db: Session, nombres: dict[int, str]) -> dict:
    """Mismo RFC de empleado con nómina en dos o más municipios durante el mismo periodo (mes de pago)."""
    base = (Cfdi.tipo == "nomina", Cfdi.periodo.is_not(None), Cfdi.estatus_sat.notin_(INVALIDOS))
    grupos = db.execute(
        select(Cfdi.rfc_receptor, Cfdi.periodo, func.sum(Cfdi.total))
        .where(*base).group_by(Cfdi.rfc_receptor, Cfdi.periodo)
        .having(func.count(distinct(Cfdi.municipio_id)) > 1)).all()
    resultado = {}
    if not grupos:
        return resultado
    rfcs = sorted({g[0] for g in grupos})
    municipios = defaultdict(set)
    for i in range(0, len(rfcs), 500):
        for rfc, periodo, mid in db.execute(
                select(Cfdi.rfc_receptor, Cfdi.periodo, Cfdi.municipio_id).distinct()
                .where(*base, Cfdi.rfc_receptor.in_(rfcs[i:i + 500]))).all():
            municipios[(rfc, periodo)].add(mid)
    for rfc, periodo, monto in grupos:
        ids = municipios[(rfc, periodo)]
        if len(ids) < 2:
            continue
        lista = ", ".join(nombres.get(i, str(i)) for i in sorted(ids))
        resultado[(MUNICIPIO_DUPLICADO, rfc, periodo)] = {
            "municipios_ids": _ids_texto(ids), "monto": Decimal(monto or 0).quantize(Decimal("0.01")),
            "detalle": f"Mismo RFC con nómina en {len(ids)} municipios durante {periodo}: {lista}."[:500]}
    return resultado


def _cruce_empleado_proveedor(db: Session, nombres: dict[int, str]) -> dict:
    """RFC que aparece al mismo tiempo en el padrón de empleados y en el de proveedores."""
    filas = db.execute(
        select(Empleado.rfc, Empleado.municipio_id, Empleado.periodo, Empleado.total_acumulado,
               Proveedor.municipio_id, Proveedor.monto_facturado)
        .join(Proveedor, Proveedor.rfc == Empleado.rfc)).all()
    por_rfc = defaultdict(lambda: {"emp": {}, "prov": {}})
    for rfc, m_emp, periodo, total_emp, m_prov, monto_prov in filas:
        por_rfc[rfc]["emp"][m_emp] = (periodo or "", total_emp)
        por_rfc[rfc]["prov"][m_prov] = monto_prov
    resultado = {}
    for rfc, d in por_rfc.items():
        emp, prov = d["emp"], d["prov"]
        periodo = max(p for p, _ in emp.values())
        n = lambda i: nombres.get(i, str(i))
        como_emp = "; ".join(f"{n(m)} ({_dinero(t)})" for m, (_, t) in sorted(emp.items()))
        como_prov = "; ".join(f"{n(m)} ({_dinero(t)})" for m, t in sorted(prov.items()))
        mismo = " Coincide el mismo municipio." if set(emp) & set(prov) else ""
        resultado[(EMPLEADO_PROVEEDOR, rfc, periodo)] = {
            "municipios_ids": _ids_texto(set(emp) | set(prov)),
            "monto": sum((Decimal(t) for t in prov.values()), Decimal(0)).quantize(Decimal("0.01")),
            "detalle": f"Mismo RFC como empleado en {como_emp} y como proveedor en {como_prov}.{mismo}"[:500]}
    return resultado


def ejecutar_cruces(db: Session) -> dict:
    """Recalcula las coincidencias. Las que el auditor ya marcó como revisadas se conservan; las pendientes que
    dejaron de detectarse (por ejemplo, porque el CFDI se canceló) se retiran junto con su alerta."""
    nombres = {m.id: m.nombre for m in db.scalars(select(Municipio))}
    detectados = {**_cruce_municipios(db, nombres), **_cruce_empleado_proveedor(db, nombres)}
    existentes = {(c.tipo, c.rfc, c.periodo): c for c in db.scalars(select(Cruce))}
    nuevos = 0
    for clave, datos in detectados.items():
        c = existentes.get(clave)
        if c:
            c.municipios_ids, c.monto, c.detalle = datos["municipios_ids"], datos["monto"], datos["detalle"]
        else:
            db.add(Cruce(tipo=clave[0], rfc=clave[1], periodo=clave[2], creado_en=_ahora(), estatus="pendiente", **datos))
            nuevos += 1
    obsoletos = [c.id for k, c in existentes.items() if k not in detectados and c.estatus == "pendiente"]
    if obsoletos:
        db.execute(delete(Alerta).where(Alerta.cruce_id.in_(obsoletos)))
        db.execute(delete(Cruce).where(Cruce.id.in_(obsoletos)))
    db.commit()
    por_tipo = defaultdict(int)
    for tipo, _, _ in detectados:
        por_tipo[tipo] += 1
    return {"municipio_duplicado": por_tipo[MUNICIPIO_DUPLICADO], "empleado_proveedor": por_tipo[EMPLEADO_PROVEEDOR],
            "nuevos": nuevos, "retirados": len(obsoletos)}
