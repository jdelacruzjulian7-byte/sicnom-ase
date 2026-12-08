"""Genera un paquete de CFDI FICTICIOS para probar SICNOM-ASE de punta a punta.   Uso: python generar_ejemplos.py [carpeta]

No son comprobantes reales ni traen sellos válidos: con el SAT real saldrían «No localizado». Úsalos con el modo demostración
(SAT_SIMULADO=true), donde el estatus depende de la primera letra del UUID: C = cancelado, D = no localizado, otra = vigente."""
import hashlib
import random
import sys
from pathlib import Path

SALIDA = Path(sys.argv[1] if len(sys.argv) > 1 else "sicnom-ejemplos")
rnd = random.Random(2026)
MUNICIPIOS = {"Chilpancingo": ("Chilpancingo de los Bravo", "MCB850101A12", "39000"),
              "Taxco": ("Taxco de Alarcón", "MTA850101B34", "40200"),
              "Iguala": ("Iguala de la Independencia", "MII850101C56", "40000")}
NOM_H = ["JOSE", "JUAN", "MIGUEL", "LUIS", "CARLOS", "JORGE", "ALEJANDRO", "RICARDO", "FERNANDO", "MANUEL", "ARTURO", "SERGIO", "RAUL", "HECTOR"]
NOM_M = ["MARIA", "ANA", "LAURA", "PATRICIA", "ROSA", "GUADALUPE", "ELIZABETH", "SILVIA", "LETICIA", "VERONICA", "CLAUDIA", "ELENA"]
APE = ["HERNANDEZ", "GARCIA", "MARTINEZ", "LOPEZ", "GONZALEZ", "PEREZ", "RODRIGUEZ", "SANCHEZ", "RAMIREZ", "FLORES", "GOMEZ", "DIAZ", "CRUZ",
       "MORALES", "ORTEGA", "ROMERO", "JIMENEZ", "VARGAS", "TORRES", "RIVERA", "MENDOZA", "CASTRO", "GUZMAN", "ORTIZ", "RAMOS", "RUIZ", "ALVAREZ",
       "SUAREZ", "VAZQUEZ", "BELTRAN", "MONTES", "FIGUEROA", "ABARCA", "ROQUE", "TAPIA", "SOLIS"]
CONS = "BCDFGHJKLMNPRSTVWXYZ"
ALNUM = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789"


def uuid_de(semilla, inicial=None):
    h = hashlib.sha1(semilla.encode()).hexdigest().upper()
    return f"{inicial or (h[0] if h[0] not in 'CD' else 'A')}{h[1:8]}-{h[8:12]}-4{h[13:16]}-8{h[17:20]}-{h[20:32]}"


def interna(t):
    return next((c for c in t[1:] if c in CONS), "X")


def persona(nombre, a1, a2, nac, sexo, sueldo):
    vocal = next((c for c in a1[1:] if c in "AEIOU"), "X")
    base = f"{a1[0]}{vocal}{a2[0]}{nombre[0]}"
    return {"nombre": f"{nombre} {a1} {a2}", "sueldo": sueldo, "rfc": f"{base}{nac}{''.join(rnd.choice(ALNUM) for _ in range(3))}",
            "curp": f"{base}{nac}{sexo}GR{interna(a1)}{interna(a2)}{interna(nombre.split()[0])}{rnd.choice(ALNUM)}{rnd.randint(0, 9)}"}


def nueva():
    sexo = rnd.choice("HM")
    return persona(rnd.choice(NOM_H if sexo == "H" else NOM_M), rnd.choice(APE), rnd.choice(APE),
                   f"{rnd.randint(70, 99):02d}{rnd.randint(1, 12):02d}{rnd.randint(1, 28):02d}", sexo, round(rnd.uniform(6500, 24000), 2))


ROBERTO = persona("ROBERTO", "SALGADO", "ASTUDILLO", "820514", "H", 14250.00)       # cobra en Chilpancingo y Taxco (mismo mes)
MARIA_G = persona("MARIA GUADALUPE", "NAVARRETE", "BAHENA", "790823", "M", 11800.00)  # cobra en Taxco e Iguala (mismo mes)
ALEJANDRO = persona("ALEJANDRO", "CATALAN", "ADAME", "850311", "H", 16900.00)        # empleado en Iguala y proveedor en Chilpancingo
TERESA = persona("TERESA", "BARRERA", "SOLIS", "880702", "M", 13400.00)              # empleada y proveedora en Taxco
PLANTILLA = {"Chilpancingo": [ROBERTO], "Taxco": [ROBERTO, MARIA_G, TERESA], "Iguala": [MARIA_G, ALEJANDRO]}
for k in MUNICIPIOS:
    while len(PLANTILLA[k]) < 12:
        PLANTILLA[k].append(nueva())

NS = ('xmlns:cfdi="http://www.sat.gob.mx/cfd/4" xmlns:nomina12="http://www.sat.gob.mx/nomina12" xmlns:tfd="http://www.sat.gob.mx/TimbreFiscalDigital" '
      'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"')
d2 = lambda v: f"{v:.2f}"
timbre = lambda u, f: f'<tfd:TimbreFiscalDigital Version="1.1" UUID="{u}" FechaTimbrado="{f}" RfcProvCertif="SPR190613I52" SelloCFD="EJEMPLO" NoCertificadoSAT="00001000000500000000" SelloSAT="EJEMPLO"/>'


def nomina(uuid, folio, emisor, nombre_mun, cp, emp, ini, fin, emision, percep, deduc, total=None, receptor=None, curp=None, con_timbre=True, version="4.0"):
    total = round(percep - deduc, 2) if total is None else total
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<cfdi:Comprobante {NS} Version="{version}" Serie="NOM" Folio="{folio}" Fecha="{emision}" '
            f'SubTotal="{d2(percep)}" Descuento="{d2(deduc)}" Total="{d2(total)}" Moneda="MXN" TipoDeComprobante="N" Exportacion="01" LugarExpedicion="{cp}">'
            f'<cfdi:Emisor Rfc="{emisor}" Nombre="MUNICIPIO DE {nombre_mun.upper()}" RegimenFiscal="603"/>'
            f'<cfdi:Receptor Rfc="{receptor or emp["rfc"]}" Nombre="{emp["nombre"]}" DomicilioFiscalReceptor="{cp}" RegimenFiscalReceptor="605" UsoCFDI="CN01"/>'
            f'<cfdi:Conceptos><cfdi:Concepto ClaveProdServ="84111505" Cantidad="1" ClaveUnidad="ACT" Descripcion="Pago de nómina" ValorUnitario="{d2(percep)}" '
            f'Importe="{d2(percep)}" Descuento="{d2(deduc)}" ObjetoImp="01"/></cfdi:Conceptos><cfdi:Complemento>'
            f'<nomina12:Nomina Version="1.2" TipoNomina="O" FechaPago="{fin}" FechaInicialPago="{ini}" FechaFinalPago="{fin}" NumDiasPagados="15" '
            f'TotalPercepciones="{d2(percep)}" TotalDeducciones="{d2(deduc)}"><nomina12:Receptor Curp="{curp or emp["curp"]}" TipoContrato="01" TipoRegimen="02" '
            f'NumEmpleado="{emp.get("num", "0001")}" PeriodicidadPago="04" ClaveEntFed="GRO"/></nomina12:Nomina>{timbre(uuid, emision) if con_timbre else ""}'
            f'</cfdi:Complemento></cfdi:Comprobante>\n')


def proveedor(uuid, serie, folio, prov_rfc, prov_nombre, mun_rfc, mun_nombre, cp, concepto, total, emision, receptor=None):
    sub = round(total / 1.16, 2)
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<cfdi:Comprobante {NS} Version="4.0" Serie="{serie}" Folio="{folio}" Fecha="{emision}" '
            f'SubTotal="{d2(sub)}" Total="{d2(total)}" Moneda="MXN" TipoDeComprobante="I" Exportacion="01" FormaPago="03" MetodoPago="PUE" LugarExpedicion="{cp}">'
            f'<cfdi:Emisor Rfc="{prov_rfc}" Nombre="{prov_nombre}" RegimenFiscal="601"/>'
            f'<cfdi:Receptor Rfc="{receptor or mun_rfc}" Nombre="{"PUBLICO EN GENERAL" if receptor else mun_nombre}" DomicilioFiscalReceptor="{cp}" RegimenFiscalReceptor="603" UsoCFDI="G03"/>'
            f'<cfdi:Conceptos><cfdi:Concepto ClaveProdServ="80141600" Cantidad="1" ClaveUnidad="E48" Descripcion="{concepto}" ValorUnitario="{d2(sub)}" Importe="{d2(sub)}" ObjetoImp="02"/></cfdi:Conceptos>'
            f'<cfdi:Impuestos TotalImpuestosTrasladados="{d2(total - sub)}"/><cfdi:Complemento>{timbre(uuid, emision)}</cfdi:Complemento></cfdi:Comprobante>\n')


def escribir(ruta, texto):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


# ------------------------------------------------------------------ NÓMINA
QUINCENAS = [("2026-09-01", "2026-09-15", "2026-09-16T08:30:00"), ("2026-09-16", "2026-09-30", "2026-10-01T09:00:00")]
CASOS = {("Iguala", 3, 1): "cancelado", ("Taxco", 5, 0): "no_localizado", ("Chilpancingo", 7, 0): "emisor_distinto", ("Iguala", 8, 0): "total_no_cuadra",
         ("Taxco", 9, 0): "curp_invalida", ("Chilpancingo", 10, 1): "rfc_generico"}
contador, duplicado_de = 0, None
for carpeta, (nombre_mun, rfc_mun, cp) in MUNICIPIOS.items():
    for pos, emp in enumerate(PLANTILLA[carpeta]):
        emp["num"] = f"{pos + 1:04d}"
        for q, (ini, fin, emision) in enumerate(QUINCENAS):
            contador += 1
            caso = CASOS.get((carpeta, pos, q))
            uuid = uuid_de(f"nom-{carpeta}-{pos}-{q}", {"cancelado": "C", "no_localizado": "D"}.get(caso))
            percep, deduc = emp["sueldo"], round(emp["sueldo"] * rnd.uniform(0.12, 0.19), 2)
            xml = nomina(uuid, f"{contador:05d}", "MXX850101Z99" if caso == "emisor_distinto" else rfc_mun, nombre_mun, cp, emp, ini, fin, emision, percep, deduc,
                         total=round(percep - deduc - 500, 2) if caso == "total_no_cuadra" else None,
                         receptor="XAXX010101000" if caso == "rfc_generico" else None, curp="CURPINVALIDA" if caso == "curp_invalida" else None)
            nombre = f"NOM_{carpeta.upper()}_{emp['rfc']}_{fin}.xml"
            escribir(SALIDA / "1_nomina" / carpeta / nombre, xml)
            if carpeta == "Chilpancingo" and duplicado_de is None:
                duplicado_de = xml

# ------------------------------------------------------------------ PROVEEDORES
def rfc_moral(sigla):
    return f"{sigla}{rnd.randint(10, 24):02d}{rnd.randint(1, 12):02d}{rnd.randint(1, 28):02d}" + "".join(rnd.choice(ALNUM) for _ in range(3))


POOL = [("PAPELERIA Y SUMINISTROS DEL SUR SA DE CV", "Papelería y artículos de oficina"), ("COMBUSTIBLES DE GUERRERO SA DE CV", "Combustible para parque vehicular"),
        ("FERRETERIA Y MATERIALES LA CEIBA SA DE CV", "Material de construcción y ferretería"), ("FARMACEUTICA DEL PACIFICO SA DE CV", "Medicamentos y material de curación"),
        ("PRODUCTOS DE LIMPIEZA MONTERREY SA DE CV", "Productos de limpieza"), ("ILUMINACION Y SERVICIOS URBANOS SA DE CV", "Mantenimiento de alumbrado público"),
        ("TECNOLOGIA Y COMPUTO DEL CENTRO SA DE CV", "Equipo de cómputo"), ("LLANTAS Y REFACCIONES TAXQUEÑA SA DE CV", "Refacciones y llantas"),
        ("IMPRESIONES Y PUBLICIDAD GUERRERENSE SA DE CV", "Servicios de impresión y publicidad"), ("BANQUETES Y EVENTOS LA PLAZA SA DE CV", "Alimentos para eventos"),
        ("AGUA PURIFICADA CRISTALINA SA DE CV", "Agua purificada"), ("MAQUINARIA Y RENTAS DEL SUR SA DE CV", "Renta de maquinaria"),
        ("SEGURIDAD PRIVADA ESCUDO SA DE CV", "Servicios de seguridad privada")]
EMPRESAS = [(n, c, rfc_moral(n[:3])) for n, c in POOL]
FANTASMA = ("SERVICIOS INTEGRALES FANTASMA SA DE CV", "Servicios profesionales diversos", "SIF190101AB7")    # 69-B definitivo
ESPEJISMO = ("DISTRIBUIDORA EL ESPEJISMO SA DE CV", "Suministros varios", "DEE180615KJ2")                      # 69-B presunto
CONSTRUCTORA = ("CONSTRUCTORA DEL PACIFICO SA DE CV", "Obra pública: pavimentación", "CPA120420MN8")
contador = 0
for idx, (carpeta, (nombre_mun, rfc_mun, cp)) in enumerate(MUNICIPIOS.items()):
    fac = [dict(emp=EMPRESAS[(i + idx * 4) % len(EMPRESAS)], total=round(rnd.uniform(2000, 60000), 2) + 0.37, ini=None, ex={}) for i in range(13)]
    if carpeta == "Chilpancingo":
        fac[0]["ini"] = "C"                                                                                         # factura cancelada
        fac[1].update(emp=EMPRESAS[1], total=22640.00, ex={"serie": "A", "folio": "1001"})                           # mismo folio, dos UUID
        fac[2].update(emp=EMPRESAS[1], total=18980.50, ex={"serie": "A", "folio": "1001"})
        fac[3].update(emp=ESPEJISMO, total=95000.00)                                                                 # presunto 69-B
        fac[4].update(emp=(ALEJANDRO["nombre"], "Servicios de consultoría", ALEJANDRO["rfc"]), total=85000.00)       # empleado en Iguala
    if carpeta == "Taxco":
        fac[0]["ini"] = "D"                                                                                          # no localizada
        fac[1].update(emp=CONSTRUCTORA, total=4850000.00)                                                            # monto atípico
        fac[2].update(emp=(TERESA["nombre"], "Servicios de capacitación", TERESA["rfc"]), total=42000.00)            # empleada de Taxco
        fac[3].update(emp=EMPRESAS[4], total=18500.00, ex={"receptor": "XAXX010101000"})                             # a público en general
    if carpeta == "Iguala":
        fac[0].update(emp=FANTASMA, total=480000.00)                                                                 # definitivo 69-B
    for i, f in enumerate(fac):
        contador += 1
        n, c, r = f["emp"]
        emision = f"2026-09-{rnd.randint(2, 28):02d}T{rnd.randint(8, 17):02d}:{rnd.randint(0, 59):02d}:00"
        escribir(SALIDA / "2_proveedores" / carpeta / f"PROV_{carpeta.upper()}_{r}_{i + 1:02d}.xml",
                 proveedor(uuid_de(f"prov-{carpeta}-{i}", f["ini"]), f["ex"].get("serie", "F"), f["ex"].get("folio", str(rnd.randint(100, 9999))), r, n, rfc_mun,
                           f"MUNICIPIO DE {nombre_mun.upper()}", cp, c, f["total"], emision, f["ex"].get("receptor")))

# ------------------------------------------------------------------ PARA RECHAZAR
R = SALIDA / "3_para_rechazar"
escribir(R / "1_malformado.xml", '<?xml version="1.0"?><cfdi:Comprobante Version="4.0"><cfdi:Emisor Rfc="MCB850101A12"')
escribir(R / "2_no_es_cfdi.xml", '<?xml version="1.0"?><factura><total>100</total></factura>\n')
escribir(R / "3_proveedor_subido_como_nomina.xml", proveedor(uuid_de("rechazo-3"), "F", "7777", EMPRESAS[0][2], EMPRESAS[0][0], "MCB850101A12",
         "MUNICIPIO DE CHILPANCINGO DE LOS BRAVO", "39000", "Papelería", 5000.00, "2026-09-10T10:00:00"))
escribir(R / "4_sin_timbre.xml", nomina(uuid_de("rechazo-4"), "99999", "MCB850101A12", "Chilpancingo", "39000", nueva(), "2026-09-01", "2026-09-15",
         "2026-09-16T08:30:00", 10000.0, 1500.0, con_timbre=False))
escribir(R / "5_version_antigua.xml", nomina(uuid_de("rechazo-5"), "99998", "MCB850101A12", "Chilpancingo", "39000", nueva(), "2026-09-01", "2026-09-15",
         "2026-09-16T08:30:00", 10000.0, 1500.0, version="3.2"))
escribir(R / "6_duplicado_de_uno_ya_cargado.xml", duplicado_de)

# ------------------------------------------------------------------ LISTA 69-B
escribir(SALIDA / "4_lista_69b" / "lista_69b_ejemplo.csv",
         "Listado completo del Art. 69-B del CFF (EJEMPLO)\nNo.,RFC,Nombre del Contribuyente,Situación del contribuyente,Número y fecha de oficio\n"
         f"1,{FANTASMA[2]},{FANTASMA[0]},Definitivo,500-05-2019-0001 15/03/2019\n2,{ESPEJISMO[2]},{ESPEJISMO[0]},Presunto,500-05-2018-0002 10/08/2018\n"
         "3,AAA010101AAA,EMPRESA AJENA UNO SA DE CV,Definitivo,500-05-2017-0003 01/02/2017\n4,BBB020202BB2,EMPRESA AJENA DOS SA DE CV,Desvirtuado,500-05-2017-0004 05/05/2017\n"
         "5,CCC030303CC3,EMPRESA AJENA TRES SA DE CV,Sentencia Favorable,500-05-2016-0005 20/09/2016\n")
print("Generado en", SALIDA.resolve(), {d.parent.name + "/" + d.name: len(list(d.glob("*.xml"))) for d in sorted(SALIDA.glob("*/*")) if d.is_dir()})
