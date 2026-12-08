"""Genera una carpeta grande de CFDI de nómina FICTICIOS (por omisión 1,000) para probar la carga de carpetas completas.
Uso:  python generar_carpeta_grande.py [cantidad] [carpeta_de_salida]
Todos son del municipio de Chilpancingo (RFC MCB850101A12); algunos archivos salen inválidos a propósito (~2 %)."""
import hashlib
import random
import sys
from pathlib import Path

CANTIDAD = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
SALIDA = Path(sys.argv[2] if len(sys.argv) > 2 else "carpeta_grande_nomina")
rnd = random.Random(7)
SALIDA.mkdir(parents=True, exist_ok=True)
LETRAS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
invalidos = 0
for i in range(CANTIDAD):
    h = hashlib.sha1(f"grande-{i}".encode()).hexdigest().upper()
    uuid = f"B{h[1:8]}-{h[8:12]}-4{h[13:16]}-8{h[17:20]}-{h[20:32]}"
    rfc = f"{LETRAS[i % 24]}{LETRAS[(i // 24) % 24]}{LETRAS[(i // 576) % 24]}X{800101 + (i % 28)}{LETRAS[i % 24]}{LETRAS[(i * 7) % 24]}{i % 10}"
    percep = round(rnd.uniform(6500, 24000), 2)
    deduc = round(percep * rnd.uniform(0.12, 0.19), 2)
    xml = (f'<?xml version="1.0" encoding="UTF-8"?>\n<cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" xmlns:nomina12="http://www.sat.gob.mx/nomina12" '
           f'xmlns:tfd="http://www.sat.gob.mx/TimbreFiscalDigital" Version="4.0" Serie="NOM" Folio="{i + 1:05d}" Fecha="2026-10-01T09:00:00" SubTotal="{percep:.2f}" '
           f'Descuento="{deduc:.2f}" Total="{percep - deduc:.2f}" Moneda="MXN" TipoDeComprobante="N" Exportacion="01" LugarExpedicion="39000">'
           f'<cfdi:Emisor Rfc="MCB850101A12" Nombre="MUNICIPIO DE CHILPANCINGO DE LOS BRAVO" RegimenFiscal="603"/>'
           f'<cfdi:Receptor Rfc="{rfc}" Nombre="EMPLEADO NUMERO {i + 1}" DomicilioFiscalReceptor="39000" RegimenFiscalReceptor="605" UsoCFDI="CN01"/>'
           f'<cfdi:Conceptos><cfdi:Concepto ClaveProdServ="84111505" Cantidad="1" ClaveUnidad="ACT" Descripcion="Pago de nómina" ValorUnitario="{percep:.2f}" '
           f'Importe="{percep:.2f}" Descuento="{deduc:.2f}" ObjetoImp="01"/></cfdi:Conceptos><cfdi:Complemento>'
           f'<nomina12:Nomina Version="1.2" TipoNomina="O" FechaPago="2026-09-30" FechaInicialPago="2026-09-16" FechaFinalPago="2026-09-30" NumDiasPagados="15" '
           f'TotalPercepciones="{percep:.2f}" TotalDeducciones="{deduc:.2f}"><nomina12:Receptor Curp="XXXX800101HGRXXX{i % 10}0" TipoContrato="01" TipoRegimen="02" '
           f'NumEmpleado="{i + 1:05d}" PeriodicidadPago="04" ClaveEntFed="GRO"/></nomina12:Nomina>'
           f'<tfd:TimbreFiscalDigital Version="1.1" UUID="{uuid}" FechaTimbrado="2026-10-01T09:00:00" SelloCFD="EJEMPLO" SelloSAT="EJEMPLO"/></cfdi:Complemento></cfdi:Comprobante>\n')
    if i % 50 == 49:                      # 2 % inválidos: archivos cortados o que no son CFDI
        xml = xml[: len(xml) // 2] if i % 100 == 49 else "<factura><total>1</total></factura>"
        invalidos += 1
    (SALIDA / f"NOM_{i + 1:05d}.xml").write_text(xml, encoding="utf-8")
(SALIDA / "leeme.txt").write_text("Este archivo no es XML: el sistema lo ignora al cargar la carpeta.\n", encoding="utf-8")
print(f"{CANTIDAD} archivos en {SALIDA.resolve()} ({invalidos} inválidos a propósito) + 1 archivo que no es XML")
