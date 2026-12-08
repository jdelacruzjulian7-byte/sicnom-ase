"""ART-05 y ART-06: padrones de empleados y proveedores por municipio (PROC-04).

Se reconstruyen a partir de los CFDI del municipio, sin contar los cancelados ni los no localizados en el SAT.
La suma de montos se hace en SQL (exacta) y pandas resuelve el 'último periodo' de cada RFC."""
from datetime import datetime, timezone
from decimal import Decimal

import pandas as pd
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from .models import Cfdi, Empleado, Proveedor

INVALIDOS = ("Cancelado", "No Encontrado")
CENT = Decimal("0.01")


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _dinero(valor) -> Decimal:
    return Decimal(valor or 0).quantize(CENT)


def _empleados(db: Session, municipio_id: int) -> list[dict]:
    q = (select(Cfdi.rfc_receptor, Cfdi.periodo, func.sum(Cfdi.total), func.count(), func.max(Cfdi.nombre_receptor),
                func.max(Cfdi.curp_receptor), func.max(Cfdi.num_empleado))
         .where(Cfdi.municipio_id == municipio_id, Cfdi.tipo == "nomina", Cfdi.estatus_sat.notin_(INVALIDOS))
         .group_by(Cfdi.rfc_receptor, Cfdi.periodo))
    filas = db.execute(q).all()
    if not filas:
        return []
    df = pd.DataFrame(filas, columns=["rfc", "periodo", "monto", "n", "nombre", "curp", "num"])
    df["periodo"] = df["periodo"].fillna("")
    ultimo = df.sort_values("periodo").groupby("rfc").tail(1).set_index("rfc")
    resumen = df.groupby("rfc").agg(total=("monto", "sum"), cfdis=("n", "sum"), nombre=("nombre", "last"),
                                    curp=("curp", "last"), num=("num", "last"))
    ahora = _ahora()
    return [{"municipio_id": municipio_id, "rfc": rfc, "nombre": r.nombre if pd.notna(r.nombre) else None,
             "curp": r.curp if pd.notna(r.curp) else None, "num_empleado": r.num if pd.notna(r.num) else None,
             "periodo": ultimo.at[rfc, "periodo"] or None, "monto_periodo": _dinero(ultimo.at[rfc, "monto"]),
             "total_acumulado": _dinero(r.total), "cfdis": int(r.cfdis), "actualizado_en": ahora}
            for rfc, r in resumen.iterrows()]


def _proveedores(db: Session, municipio_id: int) -> list[dict]:
    q = (select(Cfdi.rfc_emisor, Cfdi.fecha, Cfdi.concepto, Cfdi.nombre_emisor, Cfdi.total)
         .where(Cfdi.municipio_id == municipio_id, Cfdi.tipo == "proveedor", Cfdi.estatus_sat.notin_(INVALIDOS)))
    filas = db.execute(q).all()
    if not filas:
        return []
    df = pd.DataFrame(filas, columns=["rfc", "fecha", "concepto", "nombre", "total"]).sort_values("fecha")
    ultimo = df.groupby("rfc").tail(1).set_index("rfc")
    resumen = df.groupby("rfc").agg(monto=("total", "sum"), cfdis=("total", "size"), nombre=("nombre", "last"))
    ahora = _ahora()
    return [{"municipio_id": municipio_id, "rfc": rfc, "razon_social": r.nombre if pd.notna(r.nombre) else None,
             "monto_facturado": _dinero(r.monto), "cfdis": int(r.cfdis),
             "ultimo_concepto": ultimo.at[rfc, "concepto"] if pd.notna(ultimo.at[rfc, "concepto"]) else None,
             "ultima_fecha": ultimo.at[rfc, "fecha"].to_pydatetime(), "actualizado_en": ahora}
            for rfc, r in resumen.iterrows()]


def _insertar(db: Session, modelo, filas: list[dict]):
    for i in range(0, len(filas), 1000):
        db.execute(insert(modelo), filas[i:i + 1000])


def reconstruir_padron(db: Session, municipio_id: int) -> dict:
    """PROC-04: si el RFC ya existe se actualiza; si no, se registra como nuevo (todo en una transacción)."""
    emp, prov = _empleados(db, municipio_id), _proveedores(db, municipio_id)
    db.execute(delete(Empleado).where(Empleado.municipio_id == municipio_id))
    db.execute(delete(Proveedor).where(Proveedor.municipio_id == municipio_id))
    _insertar(db, Empleado, emp)
    _insertar(db, Proveedor, prov)
    db.commit()
    return {"empleados": len(emp), "proveedores": len(prov)}


def reconstruir_todos(db: Session) -> dict:
    ids = set(db.scalars(select(Cfdi.municipio_id).distinct())) | set(db.scalars(select(Empleado.municipio_id).distinct())) \
        | set(db.scalars(select(Proveedor.municipio_id).distinct()))
    total = {"empleados": 0, "proveedores": 0}
    for mid in sorted(ids):
        r = reconstruir_padron(db, mid)
        total["empleados"] += r["empleados"]
        total["proveedores"] += r["proveedores"]
    return total
