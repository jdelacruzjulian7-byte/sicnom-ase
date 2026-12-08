"""Consulta de estatus de CFDI en el servicio público del SAT (SOAP)."""
from decimal import Decimal

import httpx
from defusedxml import ElementTree as ET

from .config import settings

SOAP_ACTION = "http://tempuri.org/IConsultaCFDIService/Consulta"
ENVELOPE = (
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
    'xmlns:tem="http://tempuri.org/"><soapenv:Header/><soapenv:Body><tem:Consulta>'
    "<tem:expresionImpresa><![CDATA[{expresion}]]></tem:expresionImpresa>"
    "</tem:Consulta></soapenv:Body></soapenv:Envelope>"
)


class SatError(RuntimeError):
    """No se pudo consultar al SAT."""


def formatear_total(total: Decimal) -> str:
    """El SAT exige el total con 10 enteros y 6 decimales (17 caracteres)."""
    return f"{total:017.6f}"


def construir_expresion(rfc_emisor, rfc_receptor, total: Decimal, uuid) -> str:
    return f"?re={rfc_emisor}&rr={rfc_receptor}&tt={formatear_total(total)}&id={uuid}"


def _respuesta_simulada(uuid: str):
    """MODO DEMOSTRACIÓN (SAT_SIMULADO=true): responde según la primera letra del UUID, sin salir a internet.
    C = cancelado, D = no localizado, cualquier otra = vigente."""
    primero = uuid[:1].upper()
    if primero == "C":
        return "Cancelado", "S - Comprobante obtenido satisfactoriamente.", "EsCancelable: No cancelable (respuesta simulada)"
    if primero == "D":
        return "No Encontrado", "N - 602: Comprobante no encontrado (respuesta simulada).", "Respuesta simulada"
    return "Vigente", "S - Comprobante obtenido satisfactoriamente.", "EsCancelable: Cancelable sin aceptación (respuesta simulada)"


def consultar_estatus(rfc_emisor, rfc_receptor, total: Decimal, uuid):
    """Devuelve (estado, codigo_respuesta, detalle). Estado: Vigente | Cancelado | No Encontrado."""
    if settings.sat_simulado:
        return _respuesta_simulada(uuid)
    cuerpo = ENVELOPE.format(expresion=construir_expresion(rfc_emisor, rfc_receptor, total, uuid))
    headers = {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": SOAP_ACTION}
    try:
        resp = httpx.post(settings.sat_url, content=cuerpo.encode(), headers=headers,
                          timeout=settings.sat_timeout)
        resp.raise_for_status()
        raiz = ET.fromstring(resp.content)
    except Exception as exc:
        raise SatError(f"Fallo la consulta al SAT: {exc}") from exc

    campos = {}
    for el in raiz.iter():
        nombre = el.tag.rsplit("}", 1)[-1]
        if nombre in ("CodigoEstatus", "EsCancelable", "Estado", "EstatusCancelacion") and el.text:
            campos[nombre] = el.text.strip()
    if "Estado" not in campos:
        raise SatError("Respuesta del SAT sin campo Estado")
    detalle = " | ".join(f"{k}: {v}" for k, v in campos.items() if k not in ("Estado", "CodigoEstatus"))
    return campos["Estado"], campos.get("CodigoEstatus", "")[:200], detalle[:300]
