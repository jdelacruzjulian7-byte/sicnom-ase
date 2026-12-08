"""Lectura de CFDI 3.3 / 4.0 (con complemento de nómina 1.2 opcional)."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from defusedxml import ElementTree as ET


class CfdiError(ValueError):
    """El XML no es un CFDI válido para el sistema."""


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _hijo(nodo, nombre):
    for el in nodo:
        if _local(el.tag) == nombre:
            return el
    return None


def _buscar(nodo, nombre):
    for el in nodo.iter():
        if _local(el.tag) == nombre:
            return el
    return None


def _dec(valor, campo, obligatorio=True):
    if valor in (None, ""):
        if obligatorio:
            raise CfdiError(f"Falta el atributo {campo}")
        return None
    try:
        return Decimal(valor)
    except InvalidOperation as exc:
        raise CfdiError(f"Valor numérico inválido en {campo}") from exc


def _conceptos(root) -> str | None:
    """Descripción de los conceptos del comprobante (concepto de pago), recortada a 500 caracteres."""
    nodo = _hijo(root, "Conceptos")
    if nodo is None:
        return None
    textos = [(c.get("Descripcion") or "").strip() for c in nodo if _local(c.tag) == "Concepto"]
    unidos = "; ".join(t for t in textos if t)
    return unidos[:500] or None


def parse_cfdi(contenido: bytes) -> dict:
    try:
        root = ET.fromstring(contenido)
    except Exception as exc:
        raise CfdiError("XML mal formado o no permitido") from exc

    if _local(root.tag) != "Comprobante":
        raise CfdiError("El archivo no es un CFDI (no existe el nodo Comprobante)")

    version = root.get("Version")
    if version not in ("3.3", "4.0"):
        raise CfdiError(f"Versión de CFDI no soportada: {version or 'desconocida'}")

    tfd = _buscar(root, "TimbreFiscalDigital")
    if tfd is None or not tfd.get("UUID"):
        raise CfdiError("El CFDI no tiene timbre fiscal (UUID)")

    emisor = _hijo(root, "Emisor")
    receptor = _hijo(root, "Receptor")
    if emisor is None or receptor is None:
        raise CfdiError("Faltan los nodos Emisor o Receptor")

    try:
        fecha = datetime.fromisoformat(root.get("Fecha"))
    except (TypeError, ValueError) as exc:
        raise CfdiError("Fecha del comprobante inválida") from exc

    datos = {
        "uuid": tfd.get("UUID").upper(),
        "version": version,
        "tipo_comprobante": root.get("TipoDeComprobante", ""),
        "fecha": fecha,
        "serie": root.get("Serie"),
        "folio": root.get("Folio"),
        "moneda": root.get("Moneda"),
        "subtotal": _dec(root.get("SubTotal"), "SubTotal"),
        "total": _dec(root.get("Total"), "Total"),
        "rfc_emisor": emisor.get("Rfc", ""),
        "nombre_emisor": emisor.get("Nombre"),
        "rfc_receptor": receptor.get("Rfc", ""),
        "nombre_receptor": receptor.get("Nombre"),
        "concepto": _conceptos(root),
        "periodo": None,
        "es_nomina": False,
        "curp_receptor": None,
        "num_empleado": None,
        "fecha_inicial_pago": None,
        "fecha_final_pago": None,
        "total_percepciones": None,
        "total_deducciones": None,
    }

    nomina = _buscar(root, "Nomina")
    if nomina is not None:
        nom_receptor = _hijo(nomina, "Receptor")
        try:
            ini = date.fromisoformat(nomina.get("FechaInicialPago"))
            fin = date.fromisoformat(nomina.get("FechaFinalPago"))
        except (TypeError, ValueError) as exc:
            raise CfdiError("Fechas de pago de nómina inválidas") from exc
        datos.update(
            es_nomina=True,
            curp_receptor=nom_receptor.get("Curp") if nom_receptor is not None else None,
            num_empleado=nom_receptor.get("NumEmpleado") if nom_receptor is not None else None,
            fecha_inicial_pago=ini,
            fecha_final_pago=fin,
            periodo=fin.strftime("%Y-%m"),
            total_percepciones=_dec(nomina.get("TotalPercepciones"), "TotalPercepciones", False),
            total_deducciones=_dec(nomina.get("TotalDeducciones"), "TotalDeducciones", False),
        )
    return datos
