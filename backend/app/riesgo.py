"""Análisis de riesgo de CFDI: reglas fiscales explicables + detección estadística de anomalías.

El puntaje es un INDICIO para priorizar la revisión del auditor; no prueba que un CFDI sea apócrifo.
"""
import csv
import io
import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy import delete, distinct, func, insert, or_, select
from sqlalchemy.orm import Session, defer

from .models import AnalisisRiesgo, Cfdi, Municipio, Rfc69B

RFC_RE = re.compile(r"^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$")
CURP_RE = re.compile(r"^[A-Z]{4}\d{6}[HMX][A-Z]{2}[B-DF-HJ-NP-TV-Z]{3}[A-Z0-9]\d$")
GENERICOS = {"XAXX010101000", "XEXX010101000"}
MIN_MUESTRA_ML = 30


def nivel_de(score: int) -> str:
    return "alto" if score >= 60 else "medio" if score >= 30 else "bajo"


# ------------------------------------------------------------------ Reglas
def evaluar_reglas(c, ctx: dict) -> list[dict]:
    motivos: list[dict] = []

    def add(codigo, puntos, texto):
        motivos.append({"codigo": codigo, "puntos": puntos, "texto": texto})

    situacion = ctx["lista69b"].get(c.rfc_emisor)
    if situacion == "Definitivo":
        add("69B_DEFINITIVO", 70, "El emisor figura en la lista 69-B del SAT como definitivo (operaciones simuladas).")
    elif situacion == "Presunto":
        add("69B_PRESUNTO", 50, "El emisor figura en la lista 69-B del SAT como presunto.")

    if c.estatus_sat == "Cancelado":
        add("SAT_CANCELADO", 40, "El SAT reporta el comprobante como cancelado.")
    elif c.estatus_sat == "No Encontrado":
        add("SAT_NO_ENCONTRADO", 60, "El SAT no encuentra el comprobante.")

    if c.rfc_receptor in GENERICOS:
        add("RFC_GENERICO", 35 if c.tipo == "nomina" else 20, "El receptor usa un RFC genérico.")
    elif not RFC_RE.match(c.rfc_receptor or ""):
        add("RFC_RECEPTOR_INVALIDO", 30, "El RFC del receptor no tiene un formato válido.")
    if not RFC_RE.match(c.rfc_emisor or ""):
        add("RFC_EMISOR_INVALIDO", 30, "El RFC del emisor no tiene un formato válido.")

    if c.fecha and c.fecha > ctx["ahora"] + timedelta(days=1):
        add("FECHA_FUTURA", 30, "La fecha del comprobante es posterior a hoy.")

    if (c.rfc_emisor, c.serie, c.folio) in ctx["folios_repetidos"]:
        add("FOLIO_REPETIDO", 20, "El mismo emisor repite serie y folio en otro comprobante con distinto UUID.")

    if c.tipo == "nomina":
        if c.tipo_comprobante != "N":
            add("TIPO_NO_NOMINA", 15, f"Es una carga de nómina, pero el comprobante es de tipo {c.tipo_comprobante}.")
        if not c.curp_receptor or not CURP_RE.match(c.curp_receptor):
            add("CURP_INVALIDA", 15, "La CURP del trabajador falta o no tiene un formato válido.")
        if c.total_percepciones is not None and c.total_deducciones is not None:
            esperado = float(c.total_percepciones) - float(c.total_deducciones)
            if abs(float(c.total) - esperado) > 1.0:
                add("TOTAL_NO_CUADRA", 10, "El total no coincide con percepciones menos deducciones (revisar otros pagos).")
        if c.fecha_final_pago and (c.rfc_receptor, c.fecha_final_pago.strftime("%Y-%m")) in ctx["dobles"]:
            add("NOMINA_EN_VARIOS_MUNICIPIOS", 25, "La misma persona cobra nómina en más de un municipio en el mismo mes.")
        rfc_mun = ctx["municipio_rfc"].get(c.municipio_id)
        if rfc_mun and c.rfc_emisor != rfc_mun:
            add("EMISOR_NO_ES_MUNICIPIO", 20, "El emisor de la nómina no coincide con el RFC registrado del municipio.")
    else:
        total = float(c.total)
        if total >= 10000 and total % 1000 == 0:
            add("IMPORTE_REDONDO", 10, "El importe es una cifra redonda (múltiplo de mil).")
    return motivos


# ------------------------------------------------------- Modelo estadístico
def _vector(c, conteo_emisor) -> list[float]:
    perc = float(c.total_percepciones or 0)
    ratio = float(c.total_deducciones or 0) / perc if perc else 0.0
    total = float(c.total)
    return [
        math.log1p(max(total, 0)),
        ratio,
        float(c.fecha.weekday()),
        float(c.fecha.hour),
        1.0 if total >= 1000 and total % 1000 == 0 else 0.0,
        math.log1p(conteo_emisor[c.rfc_emisor]),
    ]


def detectar_atipicos(cfdis) -> set[int]:
    """IsolationForest por tipo de comprobante. Sin datos suficientes, no marca nada."""
    ids: set[int] = set()
    por_tipo = defaultdict(list)
    for c in cfdis:
        por_tipo[c.tipo].append(c)
    for lista in por_tipo.values():
        if len(lista) < MIN_MUESTRA_ML:
            continue
        conteo = Counter(c.rfc_emisor for c in lista)
        X = np.array([_vector(c, conteo) for c in lista])
        pred = IsolationForest(n_estimators=100, contamination="auto", random_state=42).fit_predict(X)
        ids.update(c.id for c, p in zip(lista, pred) if p == -1)
    return ids


# ---------------------------------------------------------------- Proceso
# El análisis se hace por bloques y solo sobre el municipio pedido: el contexto global se obtiene con agregados SQL
# (indexados) y el modelo estadístico se ajusta con una muestra y se reutiliza, para que el costo no crezca con
# cada carga a medida que la base se llena.
BLOQUE = 2000
MUESTRA_ML = 20_000
_MODELOS: dict[str, tuple] = {}  # tipo -> (modelo, comprobantes al ajustarlo)


def _contexto(db: Session) -> dict:
    dobles = {(r, p) for r, p in db.execute(
        select(Cfdi.rfc_receptor, Cfdi.periodo)
        .where(Cfdi.tipo == "nomina", Cfdi.periodo.is_not(None))
        .group_by(Cfdi.rfc_receptor, Cfdi.periodo).having(func.count(distinct(Cfdi.municipio_id)) > 1))}
    folios = {(e, s, f) for e, s, f in db.execute(
        select(Cfdi.rfc_emisor, Cfdi.serie, Cfdi.folio)
        .where(or_(Cfdi.serie.is_not(None), Cfdi.folio.is_not(None)))
        .group_by(Cfdi.rfc_emisor, Cfdi.serie, Cfdi.folio).having(func.count() > 1))}
    return {
        "ahora": datetime.now(),
        "lista69b": {r.rfc: r.situacion for r in db.scalars(select(Rfc69B))},
        "municipio_rfc": {m.id: m.rfc for m in db.scalars(select(Municipio))},
        "dobles": dobles,
        "folios_repetidos": folios,
    }


def _columnas_modelo():
    return (Cfdi.id, Cfdi.tipo, Cfdi.total, Cfdi.total_percepciones, Cfdi.total_deducciones, Cfdi.fecha, Cfdi.rfc_emisor)


def _modelo(db: Session, tipo: str):
    """Modelo de anomalías del tipo de comprobante: se ajusta con una muestra y se rehace solo si la base cambió mucho."""
    n = db.scalar(select(func.count()).select_from(Cfdi).where(Cfdi.tipo == tipo)) or 0
    if n < MIN_MUESTRA_ML:
        _MODELOS.pop(tipo, None)
        return None, {}
    conteo = Counter(dict(db.execute(select(Cfdi.rfc_emisor, func.count()).where(Cfdi.tipo == tipo).group_by(Cfdi.rfc_emisor)).all()))
    en_cache = _MODELOS.get(tipo)
    if en_cache and 0.8 * en_cache[1] <= n <= 1.25 * en_cache[1]:
        return en_cache[0], conteo
    paso = max(1, n // MUESTRA_ML)
    q = select(*_columnas_modelo()).where(Cfdi.tipo == tipo)
    if paso > 1:
        q = q.where(Cfdi.id % paso == 0)
    X = np.array([_vector(SimpleNamespace(**dict(zip(("id", "tipo", "total", "total_percepciones", "total_deducciones", "fecha", "rfc_emisor"), f))), conteo)
                  for f in db.execute(q).all()])
    modelo = IsolationForest(n_estimators=100, contamination="auto", random_state=42).fit(X)
    _MODELOS[tipo] = (modelo, n)
    return modelo, conteo


def analizar(db: Session, municipio_id: int | None = None) -> dict:
    ctx = _contexto(db)
    modelos = {t: _modelo(db, t) for t in ("nomina", "proveedor")}
    filtro = [] if municipio_id is None else [Cfdi.municipio_id == municipio_id]

    conteo, ultimo, analizados = Counter(), 0, 0
    while True:
        bloque = db.scalars(select(Cfdi).options(defer(Cfdi.xml)).where(Cfdi.id > ultimo, *filtro)
                            .order_by(Cfdi.id).limit(BLOQUE)).all()
        if not bloque:
            break
        ultimo = bloque[-1].id
        atipicos = set()
        for tipo, (modelo, cuenta) in modelos.items():
            filas = [c for c in bloque if c.tipo == tipo]
            if modelo is not None and filas:
                pred = modelo.predict(np.array([_vector(c, cuenta) for c in filas]))
                atipicos.update(c.id for c, p in zip(filas, pred) if p == -1)
        registros = []
        for c in bloque:
            motivos = evaluar_reglas(c, ctx)
            if c.id in atipicos:
                motivos.append({"codigo": "PATRON_ATIPICO", "puntos": 20,
                                "texto": "Su monto o patrón es atípico frente al resto de comprobantes del mismo tipo (modelo estadístico)."})
            score = min(100, sum(m["puntos"] for m in motivos))
            nivel = nivel_de(score)
            conteo[nivel] += 1
            registros.append({"cfdi_id": c.id, "score": score, "nivel": nivel,
                              "motivos": json.dumps(motivos, ensure_ascii=False), "analizado_en": datetime.now()})
        db.execute(delete(AnalisisRiesgo).where(AnalisisRiesgo.cfdi_id.in_([r["cfdi_id"] for r in registros])))
        db.execute(insert(AnalisisRiesgo), registros)
        db.commit()
        analizados += len(registros)
    return {"analizados": analizados, "alto": conteo["alto"], "medio": conteo["medio"], "bajo": conteo["bajo"],
            "modelo_estadistico_activo": any(m is not None for m, _ in modelos.values())}


# ------------------------------------------------------------ Lista 69-B
def _normalizar_situacion(texto: str) -> str:
    t = texto.lower()
    for clave, valor in (("definitivo", "Definitivo"), ("presunto", "Presunto"),
                         ("desvirtuado", "Desvirtuado"), ("sentencia", "Sentencia Favorable")):
        if clave in t:
            return valor
    return texto.strip()[:40]


def importar_69b(db: Session, contenido: bytes) -> dict:
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = contenido.decode("latin-1")
    filas = list(csv.reader(io.StringIO(texto)))

    cab = None
    for i, fila in enumerate(filas):
        celdas = [c.lower() for c in fila]
        ic = next((j for j, c in enumerate(celdas) if "rfc" in c), None)
        isit = next((j for j, c in enumerate(celdas) if "situaci" in c), None)
        if ic is not None and isit is not None:
            inom = next((j for j, c in enumerate(celdas) if "nombre" in c), None)
            cab = (i, ic, isit, inom)
            break
    if cab is None:
        raise ValueError("No se encontró el encabezado con las columnas RFC y Situación del contribuyente.")

    i0, ic, isit, inom = cab
    registros = {}
    for fila in filas[i0 + 1:]:
        if len(fila) <= max(ic, isit):
            continue
        rfc = fila[ic].strip().upper()
        if RFC_RE.match(rfc):
            registros[rfc] = Rfc69B(rfc=rfc, situacion=_normalizar_situacion(fila[isit]),
                                    nombre=(fila[inom].strip()[:300] if inom is not None and len(fila) > inom else None))
    if not registros:
        raise ValueError("El archivo no contiene RFC válidos.")
    db.execute(delete(Rfc69B))
    db.add_all(registros.values())
    db.commit()
    return dict(Counter(r.situacion for r in registros.values())) | {"total": len(registros)}
