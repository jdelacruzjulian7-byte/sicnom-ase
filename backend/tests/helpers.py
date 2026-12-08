"""Generador de CFDI 4.0 de prueba (nómina y proveedores)."""


def cfdi_xml(uuid, *, tipo="nomina", rfc_emisor="MCH850101AB1", rfc_receptor="PELJ850101AB1", total="10000.00",
             nombre_emisor="MUNICIPIO DE PRUEBA", nombre_receptor="JUAN PEREZ LOPEZ", fecha="2026-08-15T10:30:00",
             fin_pago="2026-08-15", concepto="Pago de nómina", curp="PELJ850101HGRRPN01") -> bytes:
    folio = uuid[:8]
    if tipo == "nomina":
        tipo_comp = "N"
        complemento = (f'<nomina12:Nomina Version="1.2" TipoNomina="O" FechaPago="{fin_pago}" FechaInicialPago="2026-08-01" '
                       f'FechaFinalPago="{fin_pago}" NumDiasPagados="15" TotalPercepciones="{total}" TotalDeducciones="0.00">'
                       f'<nomina12:Receptor Curp="{curp}" NumEmpleado="0042"/></nomina12:Nomina>')
    else:
        tipo_comp, complemento = "I", ""
    return (f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" xmlns:nomina12="http://www.sat.gob.mx/nomina12" '
            f'xmlns:tfd="http://www.sat.gob.mx/TimbreFiscalDigital" Version="4.0" Serie="T" Folio="{folio}" Fecha="{fecha}" '
            f'SubTotal="{total}" Total="{total}" Moneda="MXN" TipoDeComprobante="{tipo_comp}">'
            f'<cfdi:Emisor Rfc="{rfc_emisor}" Nombre="{nombre_emisor}"/>'
            f'<cfdi:Receptor Rfc="{rfc_receptor}" Nombre="{nombre_receptor}"/>'
            f'<cfdi:Conceptos><cfdi:Concepto Descripcion="{concepto}" Cantidad="1" Importe="{total}"/></cfdi:Conceptos>'
            f'<cfdi:Complemento>{complemento}<tfd:TimbreFiscalDigital Version="1.1" UUID="{uuid}" '
            f'FechaTimbrado="{fecha}"/></cfdi:Complemento></cfdi:Comprobante>').encode()
