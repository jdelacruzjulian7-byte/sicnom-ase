"""ART-08: generación automática de alertas (PROC-06). Es idempotente: cada condición genera una sola alerta."""
import json
from datetime import datetime, timezone

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from .models import Alerta, AnalisisRiesgo, Cfdi, Cruce, XmlRechazado
from .padrones import INVALIDOS

TIPOS = {
    "cfdi_cancelado": "CFDI cancelado",
    "cfdi_no_localizado": "CFDI no localizado en el SAT",
    "rfc_duplicado": "RFC duplicado entre municipios",
    "empleado_proveedor": "RFC empleado y proveedor",
    "xml_rechazado": "XML rechazado",
    "riesgo_ia": "Riesgo alto (IA)",
}


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _primer_municipio(ids_texto: str) -> int | None:
    partes = [p for p in ids_texto.split(",") if p]
    return int(partes[0]) if partes else None


def generar_alertas(db: Session) -> dict:
    existentes = set(db.scalars(select(Alerta.clave)))
    nuevas, ahora = [], _ahora()

    def agregar(clave, tipo, descripcion, municipio_id, **ref):
        if clave not in existentes:
            existentes.add(clave)
            nuevas.append({"clave": clave, "tipo": tipo, "descripcion": descripcion[:500], "creada_en": ahora,
                           "municipio_id": municipio_id, "estatus": "pendiente", **ref})

    # CFDI cancelados o no localizados ante el SAT
    for cid, mid, uuid, estatus, rfc, total in db.execute(
            select(Cfdi.id, Cfdi.municipio_id, Cfdi.uuid, Cfdi.estatus_sat, Cfdi.rfc_emisor, Cfdi.total)
            .where(Cfdi.estatus_sat.in_(INVALIDOS))).all():
        tipo = "cfdi_cancelado" if estatus == "Cancelado" else "cfdi_no_localizado"
        accion = "está cancelado" if estatus == "Cancelado" else "no fue localizado"
        agregar(f"cfdi:{cid}:{estatus}", tipo, f"El CFDI {uuid} del emisor {rfc} por ${float(total):,.2f} {accion} en el SAT.",
                mid, cfdi_id=cid)

    # RFC duplicados y empleado-proveedor
    for c in db.scalars(select(Cruce)):
        tipo = "rfc_duplicado" if c.tipo == "municipio_duplicado" else "empleado_proveedor"
        agregar(f"cruce:{c.id}", tipo, f"RFC {c.rfc}: {c.detalle}", _primer_municipio(c.municipios_ids), cruce_id=c.id)

    # XML rechazados por estructura (los duplicados son informativos y no generan alerta)
    for r in db.scalars(select(XmlRechazado).where(XmlRechazado.causa == "estructura")):
        agregar(f"rechazo:{r.id}", "xml_rechazado", f"Se rechazó el archivo {r.archivo}: {r.motivo}.", r.municipio_id,
                rechazo_id=r.id)

    # Riesgo alto de IA: se alerta cada CFDI de riesgo alto y se retiran las pendientes que ya no lo son
    altos = set()
    for a, c in db.execute(select(AnalisisRiesgo, Cfdi).join(Cfdi, Cfdi.id == AnalisisRiesgo.cfdi_id)
                           .where(AnalisisRiesgo.nivel == "alto")).all():
        altos.add(c.id)
        motivos = json.loads(a.motivos)
        primero = motivos[0]["texto"] if motivos else "Combinación de indicios."
        agregar(f"riesgo:{c.id}", "riesgo_ia", f"CFDI {c.uuid} con riesgo alto ({a.score}/100). {primero}",
                c.municipio_id, cfdi_id=c.id)
    obsoletas = [aid for aid, cid in db.execute(select(Alerta.id, Alerta.cfdi_id).where(
        Alerta.tipo == "riesgo_ia", Alerta.estatus == "pendiente")).all() if cid not in altos]
    if obsoletas:
        db.execute(delete(Alerta).where(Alerta.id.in_(obsoletas)))

    for i in range(0, len(nuevas), 1000):
        db.execute(insert(Alerta), nuevas[i:i + 1000])
    db.commit()
    return {"nuevas": len(nuevas), "retiradas": len(obsoletas)}
