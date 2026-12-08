import random
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

from app.riesgo import detectar_atipicos, evaluar_reglas, nivel_de

CTX = {"ahora": datetime(2026, 10, 1), "lista69b": {}, "municipio_rfc": {}, "dobles": set(), "folios_repetidos": set()}


def cfdi(**kw):
    base = dict(id=1, tipo="nomina", tipo_comprobante="N", fecha=datetime(2026, 8, 15, 10),
                rfc_emisor="MCH850101AB1", rfc_receptor="PELJ850101AB1", municipio_id=1,
                curp_receptor="PELJ850101HGRRPN01", total=Decimal("10000"),
                total_percepciones=Decimal("11000"), total_deducciones=Decimal("1000"),
                fecha_final_pago=datetime(2026, 8, 15), estatus_sat="Vigente", serie="T", folio="1")
    base.update(kw)
    return SimpleNamespace(**base)


def codigos(c, ctx=CTX):
    return {m["codigo"] for m in evaluar_reglas(c, ctx)}


def test_nomina_limpia_no_genera_motivos():
    assert codigos(cfdi()) == set()


def test_69b_definitivo_es_riesgo_alto():
    ctx = {**CTX, "lista69b": {"MCH850101AB1": "Definitivo"}}
    motivos = evaluar_reglas(cfdi(), ctx)
    assert nivel_de(sum(m["puntos"] for m in motivos)) == "alto"


def test_rfc_generico_y_curp_invalida():
    c = cfdi(rfc_receptor="XAXX010101000", curp_receptor="ABC")
    assert {"RFC_GENERICO", "CURP_INVALIDA"} <= codigos(c)


def test_doble_nomina_y_emisor_distinto_al_municipio():
    ctx = {**CTX, "dobles": {("PELJ850101AB1", "2026-08")}, "municipio_rfc": {1: "OTRO850101AA1"}}
    assert {"NOMINA_EN_VARIOS_MUNICIPIOS", "EMISOR_NO_ES_MUNICIPIO"} <= codigos(cfdi(), ctx)


def test_fecha_futura_y_total_no_cuadra():
    c = cfdi(fecha=datetime(2027, 1, 1), total=Decimal("5000"))
    assert {"FECHA_FUTURA", "TOTAL_NO_CUADRA"} <= codigos(c)


def test_proveedor_importe_redondo():
    c = cfdi(tipo="proveedor", total=Decimal("50000"))
    assert "IMPORTE_REDONDO" in codigos(c)


def test_modelo_no_marca_con_pocos_datos():
    assert detectar_atipicos([cfdi(id=i) for i in range(10)]) == set()


def test_modelo_detecta_monto_extremo():
    random.seed(1)
    lista = [cfdi(id=i, tipo="proveedor", total=Decimal(random.randint(2000, 9000)) + Decimal("0.37"),
                  rfc_emisor=f"AAA0101{i % 7:02d}AB1", fecha=datetime(2026, 8, 10 + i % 10, 11))
             for i in range(1, 80)]
    lista.append(cfdi(id=999, tipo="proveedor", total=Decimal("98000000.00"), rfc_emisor="ZZZ010101ZZ9",
                      fecha=datetime(2026, 8, 15, 3)))
    assert 999 in detectar_atipicos(lista)
