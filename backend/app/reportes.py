"""ART-09: reportes administrativos (semanal, mensual o por municipio) en PDF y Excel (PROC-07).

Alcance: comprobantes RECIBIDOS en el periodo (fecha de carga), validaciones ante el SAT registradas en el periodo,
alertas generadas en el periodo y coincidencias de RFC cuyo periodo de pago cae dentro del rango."""
import io
import json
import unicodedata
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, defer

from .alertas import TIPOS as TIPOS_ALERTA
from .bitacora import ahora
from .config import settings
from .models import (Alerta, AnalisisRiesgo, Carga, Cfdi, Cruce, Municipio, ReporteGenerado, Usuario, ValidacionSat)

NOTA = ("El puntaje de riesgo y los cruces son indicios para priorizar la revisión del auditor; por sí solos no "
        "demuestran que un comprobante sea apócrifo ni que exista una irregularidad. Este reporte considera los "
        "comprobantes recibidos en el periodo indicado.")
ESTATUS_ORDEN = ["Vigente", "Cancelado", "No Encontrado", "pendiente", "error_consulta"]
ESTATUS_TXT = {"Vigente": "Vigente", "Cancelado": "Cancelado", "No Encontrado": "No localizado",
               "pendiente": "Pendiente", "error_consulta": "Sin respuesta del SAT"}
TIPO_TXT = {"nomina": "Nómina", "proveedor": "Proveedores"}
TIPO_REPORTE_TXT = {"semanal": "Semanal", "mensual": "Mensual", "municipio": "Por municipio"}
CRUCE_TXT = {"municipio_duplicado": "RFC en varios municipios", "empleado_proveedor": "Empleado y proveedor"}

# Plantilla oficial de la Auditoría Superior del Estado de Guerrero.
PLANTILLAS = Path(__file__).resolve().parent.parent / "plantillas"
VINO = "#691C32"
VINO_OSCURO = "#721B2E"
ORO = "#BC955C"
DIRECCION = ("Avenida Lázaro Cárdenas #45, Colonia Loma Bonita, Chilpancingo, Guerrero, C.P. 39080, "
             "Edificio José Ma. Izazaga")
CONTACTO = "Tel. 01 (747) 47 1 93 70  ·  www.auditoriaguerrero.gob.mx"


class ReporteError(ValueError):
    pass


def nombre_archivo(texto: str) -> str:
    base = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return "".join(c if c.isalnum() else "_" for c in base).strip("_").lower() or "reporte"


def resolver_periodo(tipo: str, desde: date | None, hasta: date | None, hoy: date | None = None) -> tuple[date, date]:
    """Periodo por omisión: semanal = últimos 7 días; mensual = el mes de la fecha dada (o el actual);
    por municipio = el último año.

    «Hoy» se toma en la misma referencia que las fechas guardadas (UTC), para que los comprobantes cargados
    hoy nunca se queden fuera del periodo por la diferencia horaria.
    """
    hoy = hoy or datetime.now(timezone.utc).date()
    if tipo == "semanal":
        hasta = hasta or hoy
        desde = desde or hasta - timedelta(days=6)
    elif tipo == "mensual":
        base = desde or hasta or hoy
        desde = desde or base.replace(day=1)
        hasta = hasta or desde.replace(day=monthrange(desde.year, desde.month)[1])
    else:
        hasta = hasta or hoy
        desde = desde or hasta - timedelta(days=364)
    if desde > hasta:
        raise ReporteError("La fecha inicial no puede ser posterior a la final.")
    return desde, hasta


# ------------------------------------------------------------------ Datos
def _recopilar(db: Session, municipio_ids: list[int] | None, desde: date, hasta: date) -> dict:
    """Recopila los datos del reporte. `municipio_ids` None = todos; una lista vacía = ninguno."""
    inicio, fin = datetime.combine(desde, datetime.min.time()), datetime.combine(hasta + timedelta(days=1), datetime.min.time())
    municipios = {m.id: m for m in db.scalars(select(Municipio))}
    if municipio_ids is not None and not municipio_ids:
        return {"municipios": municipios, "filas": [], "validaciones": 0, "alertas": [], "cruces": []}

    q = (select(Cfdi, AnalisisRiesgo).join(Carga, Carga.id == Cfdi.carga_id)
         .outerjoin(AnalisisRiesgo, AnalisisRiesgo.cfdi_id == Cfdi.id).options(defer(Cfdi.xml))
         .where(Carga.creada_en >= inicio, Carga.creada_en < fin).order_by(Cfdi.fecha))
    qv = (select(func.count()).select_from(ValidacionSat).join(Cfdi, Cfdi.id == ValidacionSat.cfdi_id)
          .where(ValidacionSat.fecha_consulta >= inicio, ValidacionSat.fecha_consulta < fin))
    qa = select(Alerta).where(Alerta.creada_en >= inicio, Alerta.creada_en < fin).order_by(Alerta.estatus.desc(), Alerta.creada_en.desc())
    qc = select(Cruce).where(Cruce.periodo >= desde.strftime("%Y-%m"), Cruce.periodo <= hasta.strftime("%Y-%m")).order_by(Cruce.periodo.desc())
    if municipio_ids is not None:
        q = q.where(Cfdi.municipio_id.in_(municipio_ids))
        qv = qv.where(Cfdi.municipio_id.in_(municipio_ids))
        qa = qa.where(Alerta.municipio_id.in_(municipio_ids))
        qc = qc.where(or_(*[Cruce.municipios_ids.like(f"%,{i},%") for i in municipio_ids]))
    return {"municipios": municipios, "filas": db.execute(q).all(), "validaciones": db.scalar(qv) or 0,
            "alertas": db.scalars(qa).all(), "cruces": db.scalars(qc).all()}


def _ambito(mapa, municipio_id: int | None, municipios_ids: list[int] | None) -> str:
    if municipio_id and municipio_id in mapa:
        return mapa[municipio_id].nombre
    if municipios_ids is None:
        return "Todos los municipios"
    if not municipios_ids:
        return "Sin municipios asignados"
    if len(municipios_ids) <= 3:
        return ", ".join(mapa[i].nombre for i in municipios_ids if i in mapa)
    return f"{len(municipios_ids)} municipios asignados"


def _resumen(filas) -> dict:
    return {"total": len(filas), "estatus": Counter(c.estatus_sat for c, _ in filas),
            "nivel": Counter(a.nivel if a else "sin_analizar" for _, a in filas),
            "tipo": Counter(c.tipo for c, _ in filas), "monto": sum((Decimal(c.total) for c, _ in filas), Decimal(0))}


def _hallazgos(filas):
    return sorted([(c, a) for c, a in filas if a is not None and a.nivel in ("alto", "medio")], key=lambda x: (-x[1].score, x[0].id))


def _motivos(a) -> list[dict]:
    return json.loads(a.motivos) if a is not None else []


def _municipios_cruce(c: Cruce, mapa) -> str:
    return ", ".join(mapa[int(i)].nombre if int(i) in mapa else i for i in c.municipios_ids.split(",") if i)


def _titulo_ambito(tipo, desde, hasta, municipio):
    return (f"Reporte {TIPO_REPORTE_TXT[tipo].lower()}: {municipio}", f"{desde:%d/%m/%Y} al {hasta:%d/%m/%Y}")


def _ahora_txt() -> str:
    return datetime.now().strftime("%d/%m/%Y %H:%M")


# ------------------------------------------------------------------ Excel
_ENCABEZADO = PatternFill("solid", fgColor="691C32")


def _texto(ws, valor):
    """Los textos vienen de XML externos: uno que empiece con '=' no debe tomarse como fórmula."""
    if isinstance(valor, str) and valor[:1] in ("=", "+", "-", "@"):
        c = WriteOnlyCell(ws, value=valor)
        c.data_type = "s"
        return c
    return valor


def _num(ws, valor, formato="#,##0.00"):
    c = WriteOnlyCell(ws, value=float(valor) if valor is not None else None)
    c.number_format = formato
    return c


def _hoja(wb, titulo, titulos, anchos):
    ws = wb.create_sheet(titulo)
    for i, a in enumerate(anchos, 1):
        ws.column_dimensions[get_column_letter(i)].width = a
    ws.freeze_panes = "A2"
    fila = []
    for t in titulos:
        c = WriteOnlyCell(ws, value=t)
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), _ENCABEZADO, Alignment(vertical="center", wrap_text=True)
        fila.append(c)
    ws.append(fila)
    return ws


def _colorear(ws, columna, ultima):
    for nivel, color in {"alto": "F8D7DA", "medio": "FCE8B2", "bajo": "D9EAD3"}.items():
        ws.conditional_formatting.add(f"{columna}2:{columna}{max(ultima, 2)}",
                                      FormulaRule(formula=[f'{columna}2="{nivel}"'], fill=PatternFill("solid", bgColor=color)))


def _lineas_resumen(r, validaciones, alertas) -> list:
    por_estatus_alerta = Counter(a.estatus for a in alertas)
    lin = [("#Comprobantes recibidos en el periodo", None), ("Total", r["total"]), ("Monto total", r["monto"])]
    lin += [(f"Tipo: {TIPO_TXT.get(k, k)}", v) for k, v in sorted(r["tipo"].items())]
    lin += [("#Validaciones ante el SAT registradas en el periodo", None), ("Total de validaciones", validaciones)]
    lin += [("#Estatus actual de los comprobantes", None)] + [(ESTATUS_TXT[k], r["estatus"].get(k, 0)) for k in ESTATUS_ORDEN]
    lin += [("#Nivel de riesgo", None), ("Alto", r["nivel"].get("alto", 0)), ("Medio", r["nivel"].get("medio", 0)),
            ("Bajo", r["nivel"].get("bajo", 0)), ("Sin analizar", r["nivel"].get("sin_analizar", 0))]
    lin += [("#Alertas generadas en el periodo", None), ("Total de alertas", len(alertas)),
            ("Pendientes", por_estatus_alerta.get("pendiente", 0)), ("Atendidas", por_estatus_alerta.get("atendida", 0))]
    return lin


def _xlsx(d: dict, tipo, desde, hasta, municipio_id, municipios_ids, generado_por) -> bytes:
    mapa, filas = d["municipios"], d["filas"]
    ambito = _ambito(mapa, municipio_id, municipios_ids)
    wb = Workbook(write_only=True)

    ws = wb.create_sheet("Resumen")
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 26
    t = WriteOnlyCell(ws, value=_titulo_ambito(tipo, desde, hasta, ambito)[0])
    t.font = Font(bold=True, size=14, color="691C32")
    ws.append([t])
    ws.append(["Periodo", f"{desde:%d/%m/%Y} al {hasta:%d/%m/%Y}"])
    ws.append(["Generado el", _ahora_txt()])
    ws.append(["Generado por", _texto(ws, generado_por)])
    if municipio_id:
        ws.append(["RFC del municipio", mapa[municipio_id].rfc or "No registrado"])
    ws.append([])
    for etiqueta, valor in _lineas_resumen(_resumen(filas), d["validaciones"], d["alertas"]):
        if etiqueta.startswith("#"):
            c = WriteOnlyCell(ws, value=etiqueta[1:])
            c.font = Font(bold=True)
            ws.append([c])
        else:
            ws.append([etiqueta, _num(ws, valor) if isinstance(valor, Decimal) else valor])
    ws.append([])
    n = WriteOnlyCell(ws, value=NOTA)
    n.alignment = Alignment(wrap_text=True)
    ws.append([n])

    if not municipio_id:
        porm = defaultdict(list)
        for f in filas:
            porm[f[0].municipio_id].append(f)
        ws = _hoja(wb, "Por municipio", ["Municipio", "Región", "RFC", "Comprobantes", "Nómina", "Proveedores", "Monto total",
                                         "Vigentes", "Cancelados", "No localizados", "Pendientes o sin respuesta",
                                         "Riesgo alto", "Riesgo medio", "Riesgo bajo", "Sin analizar"],
                   [34, 16, 15, 14, 10, 12, 16, 10, 11, 14, 16, 11, 12, 11, 12])
        ambito_ids = sorted(municipios_ids) if municipios_ids is not None else sorted(mapa)
        for mid in ambito_ids:
            if mid not in mapa:
                continue
            m = mapa[mid]
            r = _resumen(porm.get(mid, []))
            ws.append([m.nombre, m.region or "", m.rfc or "", r["total"], r["tipo"].get("nomina", 0), r["tipo"].get("proveedor", 0),
                       _num(ws, r["monto"]), r["estatus"].get("Vigente", 0), r["estatus"].get("Cancelado", 0),
                       r["estatus"].get("No Encontrado", 0), r["estatus"].get("pendiente", 0) + r["estatus"].get("error_consulta", 0),
                       r["nivel"].get("alto", 0), r["nivel"].get("medio", 0), r["nivel"].get("bajo", 0), r["nivel"].get("sin_analizar", 0)])
        ws.auto_filter.ref = f"A1:O{len(ambito_ids) + 1}"

    ws = _hoja(wb, "Comprobantes",
               ["Fecha", "Municipio", "Tipo", "UUID", "Serie", "Folio", "RFC emisor", "Nombre emisor", "RFC receptor",
                "Nombre receptor", "Concepto", "Subtotal", "Total", "Moneda", "Estatus SAT", "Puntaje", "Nivel de riesgo",
                "Motivos", "CURP", "Periodo", "Percepciones", "Deducciones"],
               [18, 28, 12, 38, 8, 12, 15, 34, 15, 34, 40, 14, 14, 8, 20, 9, 12, 70, 20, 10, 14, 14])
    for c, a in filas:
        ws.append([c.fecha, mapa[c.municipio_id].nombre if c.municipio_id in mapa else c.municipio_id,
                   TIPO_TXT.get(c.tipo, c.tipo), c.uuid, _texto(ws, c.serie or ""), _texto(ws, c.folio or ""), c.rfc_emisor,
                   _texto(ws, c.nombre_emisor or ""), c.rfc_receptor, _texto(ws, c.nombre_receptor or ""),
                   _texto(ws, c.concepto or ""), _num(ws, c.subtotal), _num(ws, c.total), c.moneda,
                   ESTATUS_TXT.get(c.estatus_sat, c.estatus_sat), a.score if a else None, a.nivel if a else "sin analizar",
                   _texto(ws, " | ".join(m["texto"] for m in _motivos(a))), c.curp_receptor or "", c.periodo or "",
                   _num(ws, c.total_percepciones) if c.total_percepciones is not None else None,
                   _num(ws, c.total_deducciones) if c.total_deducciones is not None else None])
    ws.auto_filter.ref = f"A1:V{len(filas) + 1}"
    _colorear(ws, "Q", len(filas) + 1)

    hall = _hallazgos(filas)
    ws = _hoja(wb, "Hallazgos", ["Puntaje", "Nivel", "Municipio", "Tipo", "UUID", "RFC emisor", "Nombre emisor", "Total",
                                 "Estatus SAT", "Motivos"], [9, 10, 30, 12, 38, 15, 34, 14, 20, 90])
    for c, a in hall:
        ws.append([a.score, a.nivel, mapa[c.municipio_id].nombre if c.municipio_id in mapa else c.municipio_id,
                   TIPO_TXT.get(c.tipo, c.tipo), c.uuid, c.rfc_emisor, _texto(ws, c.nombre_emisor or ""), _num(ws, c.total),
                   ESTATUS_TXT.get(c.estatus_sat, c.estatus_sat), _texto(ws, " | ".join(m["texto"] for m in _motivos(a)))])
    ws.auto_filter.ref = f"A1:J{len(hall) + 1}"
    _colorear(ws, "B", len(hall) + 1)

    ws = _hoja(wb, "Alertas", ["Fecha", "Tipo", "Municipio", "Descripción", "Estatus", "Nota de seguimiento"], [18, 30, 30, 100, 11, 50])
    for a in d["alertas"]:
        ws.append([a.creada_en, TIPOS_ALERTA.get(a.tipo, a.tipo), mapa[a.municipio_id].nombre if a.municipio_id in mapa else "",
                   _texto(ws, a.descripcion), a.estatus, _texto(ws, a.nota or "")])

    ws = _hoja(wb, "Cruces de RFC", ["Tipo", "Periodo", "RFC", "Municipios", "Monto", "Estatus", "Detalle"], [26, 10, 15, 60, 16, 11, 110])
    for c in d["cruces"]:
        ws.append([CRUCE_TXT.get(c.tipo, c.tipo), c.periodo, c.rfc, _texto(ws, _municipios_cruce(c, mapa)), _num(ws, c.monto),
                   c.estatus, _texto(ws, c.detalle)])

    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue()


# -------------------------------------------------------------------- PDF
def _limpio(t) -> str:
    # Las fuentes estándar de PDF cubren Latin-1/cp1252: lo demás se sustituye en vez de salir como cuadros.
    return escape(str(t if t is not None else "").encode("cp1252", "replace").decode("cp1252"))


def _medidas_logo(nombre: str, alto: float) -> tuple[float, float] | None:
    ruta = PLANTILLAS / nombre
    if not ruta.is_file():
        return None
    from reportlab.lib.utils import ImageReader
    ancho, alto_px = ImageReader(str(ruta)).getSize()
    return alto * ancho / alto_px, alto


def _encabezado_oficial(canv, doc):
    """Membrete oficial: escudo tenue al centro y los tres logos institucionales arriba."""
    ancho, alto = landscape(letter)
    canv.saveState()
    escudo = PLANTILLAS / "escudo_agua.png"
    if escudo.is_file():
        lado = 11.2 * cm
        canv.drawImage(str(escudo), (ancho - lado) / 2, (alto - lado) / 2, width=lado, height=lado,
                       mask="auto", preserveAspectRatio=True)

    alto_logo = 1.65 * cm
    margen = 1.5 * cm
    ase = _medidas_logo("logoASE.png", alto_logo)
    leg = _medidas_logo("logoLegislatura.png", alto_logo)
    cal = _medidas_logo("logoCalidad.png", alto_logo)
    if ase:
        canv.drawImage(str(PLANTILLAS / "logoASE.png"), margen, alto - 2.45 * cm, width=ase[0], height=ase[1],
                       mask="auto", preserveAspectRatio=True)
    if leg:
        canv.drawImage(str(PLANTILLAS / "logoLegislatura.png"), (ancho - leg[0]) / 2, alto - 2.45 * cm,
                       width=leg[0], height=leg[1], mask="auto", preserveAspectRatio=True)
    if cal:
        canv.drawImage(str(PLANTILLAS / "logoCalidad.png"), ancho - margen - cal[0], alto - 2.45 * cm,
                       width=cal[0], height=cal[1], mask="auto", preserveAspectRatio=True)

    canv.setStrokeColor(colors.HexColor(ORO))
    canv.setLineWidth(1.2)
    canv.line(margen, alto - 2.85 * cm, ancho - margen, alto - 2.85 * cm)
    canv.setFont("Helvetica-Bold", 7.5)
    canv.setFillColor(colors.HexColor(VINO))
    canv.drawCentredString(ancho / 2, alto - 3.28 * cm, "AUDITORÍA SUPERIOR DEL ESTADO DE GUERRERO")
    canv.setFont("Helvetica", 6.8)
    canv.setFillColor(colors.HexColor("#6b5a5f"))
    canv.drawCentredString(ancho / 2, alto - 3.62 * cm, "Sistema de Validación y Cruce de Nóminas Municipales · SICNOM-ASE")
    canv.restoreState()


class _MembreteCanvas(pdfcanvas.Canvas):
    """Canvas que conoce el total de páginas para escribir «Página X de Y»."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._paginas = []

    def showPage(self):
        self._paginas.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._paginas)
        for estado in self._paginas:
            self.__dict__.update(estado)
            self._pie_de_pagina(total)
            super().showPage()
        super().save()

    def _pie_de_pagina(self, total: int):
        ancho, _ = landscape(letter)
        banda = 1.35 * cm
        self.saveState()
        self.setFillColor(colors.HexColor(VINO_OSCURO))
        self.rect(0, 0, ancho, banda, fill=1, stroke=0)
        self.setFillColor(colors.white)
        self.setFont("Helvetica", 6.4)
        self.drawCentredString(ancho / 2, 0.92 * cm, DIRECCION)
        self.drawCentredString(ancho / 2, 0.55 * cm, CONTACTO)
        self.setFont("Helvetica-Bold", 6.8)
        self.drawRightString(ancho - 1.1 * cm, 0.92 * cm, f"Página {self._pageNumber} de {total}")
        self.restoreState()


def _pdf(d: dict, tipo, desde, hasta, municipio_id, municipios_ids, generado_por) -> bytes:
    mapa, filas = d["municipios"], d["filas"]
    ambito = _ambito(mapa, municipio_id, municipios_ids)
    r = _resumen(filas)
    base = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=base["Title"], fontName="Helvetica-Bold", fontSize=17,
                        textColor=colors.HexColor(VINO), alignment=0, spaceAfter=3)
    h2 = ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=11.5,
                        textColor=colors.HexColor(VINO), spaceBefore=13, spaceAfter=6, keepWithNext=1)
    txt = ParagraphStyle("txt", parent=base["BodyText"], fontName="Helvetica", fontSize=9.2, leading=12.2)
    chico = ParagraphStyle("chico", parent=txt, fontSize=7.8, leading=9.8)
    aviso = ParagraphStyle("aviso", parent=txt, textColor=colors.HexColor("#8a5a00"))
    P = lambda t, s=txt: Paragraph(_limpio(t), s)
    dinero = lambda v: f"${float(v):,.2f}"

    def tabla(datos, anchos, encabezado=True, der=()):
        t = Table(datos, colWidths=anchos, repeatRows=1 if encabezado else 0, hAlign="LEFT")
        est = [("FONTNAME", (0, 0), (-1, -1), "Helvetica"), ("FONTSIZE", (0, 0), (-1, -1), 8.4),
               ("VALIGN", (0, 0), (-1, -1), "TOP"),
               ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e3d6d9")),
               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FBF7F3")])]
        if encabezado:
            est += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(VINO)),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
        est += [("ALIGN", (c, 0), (c, -1), "RIGHT") for c in der]
        t.setStyle(TableStyle(est))
        return t

    alertas = d["alertas"]
    el = [P(_titulo_ambito(tipo, desde, hasta, ambito)[0], h1),
          P(f"Periodo: {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}. Generado el {_ahora_txt()} por {generado_por}", chico),
          Spacer(1, 6),
          tabla([[P("Tipo de reporte"), P(TIPO_REPORTE_TXT[tipo])], [P("Municipio(s)"), P(ambito)],
                 [P("Comprobantes recibidos"), P(f"{r['total']:,}")], [P("Monto total"), P(dinero(r["monto"]))],
                 [P("Validaciones ante el SAT"), P(f"{d['validaciones']:,}")],
                 [P("Alertas generadas"), P(f"{len(alertas):,}")]],
                [5 * cm, 10 * cm], encabezado=False)]

    el.append(P("1. Estado de los comprobantes ante el SAT", h2))
    if r["total"] == 0:
        el.append(P("No se recibieron comprobantes en este periodo."))
    else:
        datos = [["Estatus", "Comprobantes", "Porcentaje"]]
        for k in ESTATUS_ORDEN:
            n = r["estatus"].get(k, 0)
            datos.append([ESTATUS_TXT[k], f"{n:,}", f"{n / r['total']:.1%}"])
        el.append(tabla(datos, [7 * cm, 4 * cm, 4 * cm], der=(1, 2)))
        pend = r["estatus"].get("pendiente", 0) + r["estatus"].get("error_consulta", 0)
        if pend:
            el += [Spacer(1, 4), P((f"{pend:,} comprobante aún no tiene respuesta del SAT" if pend == 1 else f"{pend:,} comprobantes aún no tienen respuesta del SAT")
                                    + "; el reporte puede cambiar al terminar la validación.", aviso)]

    el.append(P("2. Análisis de riesgo", h2))
    sin = r["nivel"].get("sin_analizar", 0)
    el.append(tabla([["Nivel", "Comprobantes"], ["Alto", f"{r['nivel'].get('alto', 0):,}"], ["Medio", f"{r['nivel'].get('medio', 0):,}"],
                     ["Bajo", f"{r['nivel'].get('bajo', 0):,}"], ["Sin analizar", f"{sin:,}"]], [7 * cm, 4 * cm], der=(1,)))
    if sin:
        el += [Spacer(1, 4), P("Hay comprobantes sin analizar. Ejecuta el análisis de riesgo en el sistema y vuelve a generar el reporte.", aviso)]

    el.append(P("3. Alertas generadas en el periodo", h2))
    if not alertas:
        el.append(P("No se generaron alertas en este periodo."))
    else:
        cuenta = Counter((a.tipo, a.estatus) for a in alertas)
        datos = [["Tipo de alerta", "Pendientes", "Atendidas"]]
        for tipo_a in TIPOS_ALERTA:
            p, a_ = cuenta.get((tipo_a, "pendiente"), 0), cuenta.get((tipo_a, "atendida"), 0)
            if p or a_:
                datos.append([TIPOS_ALERTA[tipo_a], f"{p:,}", f"{a_:,}"])
        el.append(tabla(datos, [8 * cm, 3.5 * cm, 3.5 * cm], der=(1, 2)))
        el += [Spacer(1, 6), tabla([["Fecha", "Tipo", "Descripción", "Estatus"]] + [
            [f"{a.creada_en:%d/%m/%Y}", P(TIPOS_ALERTA.get(a.tipo, a.tipo), chico), P(a.descripcion[:260], chico), a.estatus.capitalize()]
            for a in alertas[:15]], [2.2 * cm, 4.5 * cm, 16 * cm, 2.4 * cm])]
        if len(alertas) > 15:
            el += [Spacer(1, 4), P(f"Se muestran 15 de {len(alertas):,} alertas. El detalle completo está en el reporte de Excel.", chico)]

    hall = _hallazgos(filas)
    el.append(P("4. Hallazgos prioritarios (riesgo alto y medio)", h2))
    if not hall:
        el.append(P("No hay comprobantes con riesgo alto o medio."))
    else:
        datos = [["Riesgo", "UUID", "RFC emisor", "Total", "SAT", "Motivos"]]
        for c, a in hall[:25]:
            datos.append([P(f"{a.nivel.capitalize()} ({a.score})", chico), P(c.uuid, chico), P(c.rfc_emisor, chico), P(dinero(c.total), chico),
                          P(ESTATUS_TXT.get(c.estatus_sat, c.estatus_sat), chico), P(" ".join(m["texto"] for m in _motivos(a))[:400], chico)])
        el.append(tabla(datos, [2.1 * cm, 6 * cm, 3 * cm, 2.6 * cm, 2.6 * cm, 8 * cm]))
        if len(hall) > 25:
            el += [Spacer(1, 4), P(f"Se muestran 25 de {len(hall):,} hallazgos. El detalle completo está en el reporte de Excel.", chico)]

    el.append(P("5. Coincidencias de RFC", h2))
    cruces = d["cruces"]
    if not cruces:
        el.append(P("No se encontraron coincidencias en el periodo."))
    else:
        datos = [["Tipo", "Mes", "RFC", "Municipios", "Estatus"]]
        for c in cruces[:30]:
            datos.append([P(CRUCE_TXT.get(c.tipo, c.tipo), chico), c.periodo or "—", c.rfc, P(_municipios_cruce(c, mapa), chico), c.estatus.capitalize()])
        el.append(tabla(datos, [4.5 * cm, 2 * cm, 3.4 * cm, 12 * cm, 2.6 * cm]))
        if len(cruces) > 30:
            el += [Spacer(1, 4), P(f"Se muestran 30 de {len(cruces):,} coincidencias. El detalle completo está en el reporte de Excel.", chico)]

    el += [P("Nota metodológica", h2), P(NOTA)]

    salida = io.BytesIO()
    SimpleDocTemplate(salida, pagesize=landscape(letter), leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=5.3 * cm,
                      bottomMargin=2.2 * cm, title=_titulo_ambito(tipo, desde, hasta, ambito)[0],
                      author="Auditoría Superior del Estado de Guerrero").build(
        el, onFirstPage=_encabezado_oficial, onLaterPages=_encabezado_oficial, canvasmaker=_MembreteCanvas)
    return salida.getvalue()


# ----------------------------------------------------- Generación y registro
def generar(db: Session, usuario: Usuario, tipo: str, formato: str, municipio_id: int | None,
            desde: date | None, hasta: date | None,
            permitidos: list[int] | None = None) -> ReporteGenerado:
    """RF-28 a RF-30. `permitidos` limita el reporte a los municipios asignados al Director."""
    if tipo not in TIPO_REPORTE_TXT:
        raise ReporteError("El tipo de reporte debe ser semanal, mensual o municipio.")
    if formato not in ("pdf", "xlsx"):
        raise ReporteError("El formato debe ser pdf o xlsx.")
    if tipo == "municipio" and not municipio_id:
        raise ReporteError("El reporte por municipio requiere elegir un municipio.")
    if municipio_id:
        if not db.get(Municipio, municipio_id):
            raise ReporteError("El municipio no existe.")
        if permitidos is not None and municipio_id not in permitidos:
            raise ReporteError("El municipio no está asignado a tu perfil.")
    desde, hasta = resolver_periodo(tipo, desde, hasta)
    municipios_ids = [municipio_id] if municipio_id else permitidos
    datos = _recopilar(db, municipios_ids, desde, hasta)
    contenido = (_pdf if formato == "pdf" else _xlsx)(datos, tipo, desde, hasta, municipio_id, municipios_ids,
                                                       usuario.nombre)
    ambito = _ambito(datos["municipios"], municipio_id, municipios_ids)

    carpeta = Path(settings.reportes_dir)
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = f"{uuid4().hex}.{formato}"
    (carpeta / archivo).write_bytes(contenido)
    fila = ReporteGenerado(
        tipo=tipo, formato=formato, periodo_inicio=desde, periodo_fin=hasta, municipio_id=municipio_id,
        municipios=ambito,
        municipios_ids=("," + ",".join(str(i) for i in municipios_ids) + ",") if municipios_ids is not None else None,
        total_validaciones=datos["validaciones"], total_alertas=len(datos["alertas"]), archivo=archivo,
        tamano=len(contenido), generado_por=usuario.id, creado_en=ahora())
    db.add(fila)
    db.commit()
    return fila


def nombre_descarga(fila: ReporteGenerado) -> str:
    return f"reporte_{fila.tipo}_{nombre_archivo(fila.municipios)}_{fila.periodo_inicio:%Y%m%d}_{fila.periodo_fin:%Y%m%d}.{fila.formato}"
