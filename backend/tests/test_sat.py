from decimal import Decimal

import httpx
import pytest

from app import sat_service
from app.sat_service import SatError, consultar_estatus, construir_expresion, formatear_total

RESPUESTA = """<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>
<ConsultaResponse xmlns="http://tempuri.org/"><ConsultaResult
 xmlns:a="http://schemas.datacontract.org/2004/07/Sat.Cfdi.Negocio.ConsultaCfdi.Servicio"
 xmlns:i="http://www.w3.org/2001/XMLSchema-instance"><a:CodigoEstatus>S - Comprobante obtenido satisfactoriamente.</a:CodigoEstatus>
<a:EsCancelable>Cancelable sin aceptación</a:EsCancelable><a:Estado>{estado}</a:Estado><a:EstatusCancelacion/>
</ConsultaResult></ConsultaResponse></s:Body></s:Envelope>"""


def _responder(monkeypatch, cuerpo=None, error=None, capturar=None):
    def falso(url, content, headers, timeout):
        if capturar is not None:
            capturar.update(url=url, content=content.decode(), headers=headers)
        if error:
            raise error
        return httpx.Response(200, content=cuerpo.encode(), request=httpx.Request("POST", url))
    monkeypatch.setattr(sat_service.httpx, "post", falso)


@pytest.mark.parametrize("estado", ["Vigente", "Cancelado", "No Encontrado"])
def test_estados_del_sat(monkeypatch, estado):
    _responder(monkeypatch, RESPUESTA.format(estado=estado))
    e, codigo, detalle = consultar_estatus("AAA010101AAA", "BBBB800101AB1", Decimal("100.5"), "UUID-1")
    assert e == estado and codigo.startswith("S - Comprobante") and "EsCancelable: Cancelable sin aceptación" in detalle


def test_solicitud_enviada_al_sat(monkeypatch):
    visto = {}
    _responder(monkeypatch, RESPUESTA.format(estado="Vigente"), capturar=visto)
    consultar_estatus("AAA010101AAA", "BBBB800101AB1", Decimal("10450.55"), "6128396F-C09B-4EC6-8699-43C5F7E3B230")
    assert "?re=AAA010101AAA&rr=BBBB800101AB1&tt=0000010450.550000&id=6128396F-C09B-4EC6-8699-43C5F7E3B230" in visto["content"]
    assert visto["headers"]["SOAPAction"] == "http://tempuri.org/IConsultaCFDIService/Consulta"
    assert formatear_total(Decimal("1")) == "0000000001.000000" and len(formatear_total(Decimal("99999.99"))) == 17


def test_fallas_del_sat_se_reportan_como_error(monkeypatch):
    _responder(monkeypatch, error=httpx.ConnectTimeout("tiempo agotado"))
    with pytest.raises(SatError):
        consultar_estatus("A", "B", Decimal("1"), "U")
    _responder(monkeypatch, "<s:Envelope xmlns:s='x'><s:Body/></s:Envelope>")
    with pytest.raises(SatError, match="sin campo Estado"):
        consultar_estatus("A", "B", Decimal("1"), "U")
    _responder(monkeypatch, "esto no es xml")
    with pytest.raises(SatError):
        consultar_estatus("A", "B", Decimal("1"), "U")


@pytest.mark.parametrize("uuid,esperado", [("C0000000-0000-4000-8000-000000000000", "Cancelado"),
                                           ("D0000000-0000-4000-8000-000000000000", "No Encontrado"),
                                           ("A0000000-0000-4000-8000-000000000000", "Vigente")])
def test_modo_demostracion_no_sale_a_internet(monkeypatch, uuid, esperado):
    from app.config import settings
    monkeypatch.setattr(settings, "sat_simulado", True)
    _responder(monkeypatch, error=httpx.ConnectError("no debe llamarse"))
    estado, codigo, detalle = consultar_estatus("A", "B", Decimal("1"), uuid)
    assert estado == esperado and "simulada" in detalle + codigo


def test_produccion_rechaza_el_sat_simulado(monkeypatch):
    from app.config import settings
    from app.seed import verificar_configuracion
    monkeypatch.setattr(settings, "secret_key", "x" * 40)
    monkeypatch.setattr(settings, "admin_password", "UnaClaveMuyLarga-987")
    monkeypatch.setattr(settings, "https", True)
    monkeypatch.setattr(settings, "sat_simulado", True)
    assert any("SAT_SIMULADO" in p for p in verificar_configuracion(hay_usuarios=True))
