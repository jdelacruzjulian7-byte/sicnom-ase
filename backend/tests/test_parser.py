from decimal import Decimal
from pathlib import Path

import pytest

from app.cfdi_parser import CfdiError, parse_cfdi
from app.sat_service import construir_expresion

XML = Path(__file__).parent / "fixtures" / "nomina_ejemplo.xml"


def test_parsea_nomina():
    d = parse_cfdi(XML.read_bytes())
    assert d["uuid"] == "6128396F-C09B-4EC6-8699-43C5F7E3B230"
    assert d["es_nomina"] is True
    assert d["total"] == Decimal("10450.55")
    assert d["curp_receptor"] == "PELJ850101HGRRPN01"
    assert str(d["fecha_final_pago"]) == "2026-08-15"


def test_rechaza_xml_que_no_es_cfdi():
    with pytest.raises(CfdiError):
        parse_cfdi(b"<hola/>")


def test_rechaza_xml_mal_formado():
    with pytest.raises(CfdiError):
        parse_cfdi(b"esto no es xml")


def test_expresion_sat_total_17_caracteres():
    e = construir_expresion("AAA010101AAA", "BBB010101BBB", Decimal("10450.55"), "UUID-X")
    assert "&tt=0000010450.550000&" in e
