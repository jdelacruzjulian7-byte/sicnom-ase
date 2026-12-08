from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (Boolean, Column, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Table, Text,
                        UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Municipio(Base):
    __tablename__ = "municipios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), unique=True)
    rfc: Mapped[str | None] = mapped_column(String(13))
    clave_inegi: Mapped[str | None] = mapped_column(String(10), unique=True)
    region: Mapped[str | None] = mapped_column(String(20))
    estatus: Mapped[str] = mapped_column(String(10), default="activo", server_default="activo")  # activo | inactivo


class Carga(Base):
    __tablename__ = "cargas"

    id: Mapped[int] = mapped_column(primary_key=True)
    municipio_id: Mapped[int] = mapped_column(ForeignKey("municipios.id"))
    tipo: Mapped[str] = mapped_column(String(20))  # nomina | proveedor
    creada_en: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    total_archivos: Mapped[int] = mapped_column(default=0)
    procesados: Mapped[int] = mapped_column(default=0)
    duplicados: Mapped[int] = mapped_column(default=0)
    con_error: Mapped[int] = mapped_column(default=0)
    estado: Mapped[str] = mapped_column(String(20), default="recibida")  # recibida | validada

    municipio: Mapped[Municipio] = relationship()


class Cfdi(Base):
    __tablename__ = "cfdis"
    __table_args__ = (Index("ix_cfdis_cruce", "tipo", "periodo", "rfc_receptor"),
                      Index("ix_cfdis_folio", "rfc_emisor", "serie", "folio"))

    id: Mapped[int] = mapped_column(primary_key=True)
    carga_id: Mapped[int] = mapped_column(ForeignKey("cargas.id"), index=True)
    municipio_id: Mapped[int] = mapped_column(ForeignKey("municipios.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(20), index=True)  # nomina | proveedor

    uuid: Mapped[str] = mapped_column(String(36), unique=True)
    version: Mapped[str] = mapped_column(String(5))
    tipo_comprobante: Mapped[str] = mapped_column(String(2))
    fecha: Mapped[datetime] = mapped_column(DateTime)
    serie: Mapped[str | None] = mapped_column(String(25))
    folio: Mapped[str | None] = mapped_column(String(40))
    moneda: Mapped[str | None] = mapped_column(String(5))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    total: Mapped[Decimal] = mapped_column(Numeric(18, 6))

    rfc_emisor: Mapped[str] = mapped_column(String(13), index=True)
    nombre_emisor: Mapped[str | None] = mapped_column(String(300))
    rfc_receptor: Mapped[str] = mapped_column(String(13), index=True)
    nombre_receptor: Mapped[str | None] = mapped_column(String(300))

    # Complemento de nómina (solo si tipo == nomina)
    curp_receptor: Mapped[str | None] = mapped_column(String(18), index=True)
    num_empleado: Mapped[str | None] = mapped_column(String(40))
    fecha_inicial_pago: Mapped[date | None] = mapped_column(Date)
    fecha_final_pago: Mapped[date | None] = mapped_column(Date)
    total_percepciones: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    total_deducciones: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    periodo: Mapped[str | None] = mapped_column(String(7), index=True)  # AAAA-MM del fin de pago (nómina)
    concepto: Mapped[str | None] = mapped_column(String(500))

    # Validación SAT
    estatus_sat: Mapped[str] = mapped_column(String(30), default="pendiente", index=True)
    estatus_sat_detalle: Mapped[str | None] = mapped_column(String(300))
    validado_en: Mapped[datetime | None] = mapped_column(DateTime)

    xml: Mapped[str] = mapped_column(Text)


class AnalisisRiesgo(Base):
    """Resultado del análisis de riesgo por comprobante (tabla aparte: no altera `cfdis`)."""
    __tablename__ = "analisis_riesgo"

    cfdi_id: Mapped[int] = mapped_column(ForeignKey("cfdis.id"), primary_key=True)
    score: Mapped[int] = mapped_column(default=0)
    nivel: Mapped[str] = mapped_column(String(10), index=True)  # bajo | medio | alto
    motivos: Mapped[str] = mapped_column(Text, default="[]")  # JSON: [{codigo, texto, puntos}]
    analizado_en: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Rfc69B(Base):
    """Listado del SAT del Art. 69-B del CFF (empresas que facturan operaciones simuladas)."""
    __tablename__ = "lista_69b"

    rfc: Mapped[str] = mapped_column(String(13), primary_key=True)
    nombre: Mapped[str | None] = mapped_column(String(300))
    situacion: Mapped[str] = mapped_column(String(40))  # Presunto | Desvirtuado | Definitivo | Sentencia Favorable


class Permiso(Base):
    __tablename__ = "permisos"

    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    modulo: Mapped[str] = mapped_column(String(60))
    descripcion: Mapped[str | None] = mapped_column(String(300))


roles_permisos = Table(
    "roles_permisos", Base.metadata,
    Column("rol_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permiso_id", ForeignKey("permisos.id", ondelete="CASCADE"), primary_key=True),
)


class Rol(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    descripcion: Mapped[str | None] = mapped_column(String(300))
    es_sistema: Mapped[bool] = mapped_column(Boolean, default=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    permisos: Mapped[list[Permiso]] = relationship(secondary=roles_permisos, lazy="selectin")


usuarios_municipios = Table(
    "usuarios_municipios", Base.metadata,
    Column("usuario_id", ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True),
    Column("municipio_id", ForeignKey("municipios.id", ondelete="CASCADE"), primary_key=True),
)


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    rol: Mapped[str] = mapped_column(String(30), default="auditor")  # clave del rol
    rol_id: Mapped[int | None] = mapped_column(ForeignKey("roles.id"))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    rol_ref: Mapped[Rol | None] = relationship(lazy="selectin")
    municipios: Mapped[list[Municipio]] = relationship(secondary=usuarios_municipios, lazy="selectin")


class IntentoLogin(Base):
    """Intentos de inicio de sesión fallidos (para limitar fuerza bruta)."""
    __tablename__ = "intentos_login"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(160), index=True)
    ip: Mapped[str] = mapped_column(String(45), index=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)


# ----------------------------------------------------------------------------------------------
# Artefactos del modelado de negocio (ART-04 a ART-10)
# ----------------------------------------------------------------------------------------------
class ValidacionSat(Base):
    """ART-04: cada consulta al SAT queda registrada (historial); `cfdis.estatus_sat` guarda la última."""
    __tablename__ = "validaciones_sat"

    id: Mapped[int] = mapped_column(primary_key=True)
    cfdi_id: Mapped[int] = mapped_column(ForeignKey("cfdis.id"), index=True)
    estatus: Mapped[str] = mapped_column(String(30))  # Vigente | Cancelado | No Encontrado | error_consulta
    codigo_respuesta: Mapped[str | None] = mapped_column(String(200))
    detalle: Mapped[str | None] = mapped_column(String(300))
    fecha_consulta: Mapped[datetime] = mapped_column(DateTime, index=True)


class Empleado(Base):
    """ART-05: padrón de empleados por municipio, construido desde los CFDI de nómina."""
    __tablename__ = "empleados"
    __table_args__ = (UniqueConstraint("municipio_id", "rfc", name="uq_empleado_municipio_rfc"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    municipio_id: Mapped[int] = mapped_column(ForeignKey("municipios.id"), index=True)
    rfc: Mapped[str] = mapped_column(String(13), index=True)
    nombre: Mapped[str | None] = mapped_column(String(300))
    curp: Mapped[str | None] = mapped_column(String(18))
    num_empleado: Mapped[str | None] = mapped_column(String(40))
    periodo: Mapped[str | None] = mapped_column(String(7))  # último periodo con pago
    monto_periodo: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)  # percibido en ese periodo
    total_acumulado: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    cfdis: Mapped[int] = mapped_column(Integer, default=0)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime)


class Proveedor(Base):
    """ART-06: padrón de proveedores por municipio, construido desde los CFDI de proveedores."""
    __tablename__ = "proveedores"
    __table_args__ = (UniqueConstraint("municipio_id", "rfc", name="uq_proveedor_municipio_rfc"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    municipio_id: Mapped[int] = mapped_column(ForeignKey("municipios.id"), index=True)
    rfc: Mapped[str] = mapped_column(String(13), index=True)
    razon_social: Mapped[str | None] = mapped_column(String(300))
    monto_facturado: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    cfdis: Mapped[int] = mapped_column(Integer, default=0)
    ultimo_concepto: Mapped[str | None] = mapped_column(String(500))
    ultima_fecha: Mapped[datetime | None] = mapped_column(DateTime)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime)


class Cruce(Base):
    """ART-07: coincidencias de RFC entre municipios o entre padrones de empleados y proveedores."""
    __tablename__ = "cruces"
    __table_args__ = (UniqueConstraint("tipo", "rfc", "periodo", name="uq_cruce"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    rfc: Mapped[str] = mapped_column(String(13), index=True)
    tipo: Mapped[str] = mapped_column(String(25), index=True)  # municipio_duplicado | empleado_proveedor
    periodo: Mapped[str] = mapped_column(String(7), default="")
    municipios_ids: Mapped[str] = mapped_column(String(300))  # ",1,5,9,": permite filtrar con LIKE
    detalle: Mapped[str] = mapped_column(String(500))
    monto: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    estatus: Mapped[str] = mapped_column(String(10), default="pendiente", index=True)  # pendiente | revisado
    creado_en: Mapped[datetime] = mapped_column(DateTime)
    revisado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    revisado_en: Mapped[datetime | None] = mapped_column(DateTime)
    nota: Mapped[str | None] = mapped_column(String(500))


class XmlRechazado(Base):
    """XML que no se pudo registrar (estructura inválida o UUID duplicado); el administrador verifica su estructura."""
    __tablename__ = "xml_rechazados"

    id: Mapped[int] = mapped_column(primary_key=True)
    carga_id: Mapped[int] = mapped_column(ForeignKey("cargas.id"), index=True)
    municipio_id: Mapped[int] = mapped_column(ForeignKey("municipios.id"), index=True)
    archivo: Mapped[str] = mapped_column(String(255))
    causa: Mapped[str] = mapped_column(String(12))  # estructura | duplicado
    motivo: Mapped[str] = mapped_column(String(300))
    contenido: Mapped[str | None] = mapped_column(Text)
    creado_en: Mapped[datetime] = mapped_column(DateTime)


class Alerta(Base):
    """ART-08: alertas del sistema (CFDI cancelado, RFC duplicado, XML rechazado, riesgo IA...)."""
    __tablename__ = "alertas"

    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(80), unique=True)  # evita generar la misma alerta dos veces
    tipo: Mapped[str] = mapped_column(String(25), index=True)
    descripcion: Mapped[str] = mapped_column(String(500))
    creada_en: Mapped[datetime] = mapped_column(DateTime, index=True)
    municipio_id: Mapped[int | None] = mapped_column(ForeignKey("municipios.id"), index=True)
    estatus: Mapped[str] = mapped_column(String(10), default="pendiente", index=True)  # pendiente | atendida
    cfdi_id: Mapped[int | None] = mapped_column(ForeignKey("cfdis.id"))
    cruce_id: Mapped[int | None] = mapped_column(ForeignKey("cruces.id"))
    rechazo_id: Mapped[int | None] = mapped_column(ForeignKey("xml_rechazados.id"))
    atendida_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    atendida_en: Mapped[datetime | None] = mapped_column(DateTime)
    nota: Mapped[str | None] = mapped_column(String(500))


class ReporteGenerado(Base):
    """ART-09: historial de reportes administrativos generados (el archivo se guarda en disco)."""
    __tablename__ = "reportes_generados"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(15))  # semanal | mensual | municipio
    formato: Mapped[str] = mapped_column(String(5))  # pdf | xlsx
    periodo_inicio: Mapped[date] = mapped_column(Date)
    periodo_fin: Mapped[date] = mapped_column(Date)
    municipio_id: Mapped[int | None] = mapped_column(ForeignKey("municipios.id"), index=True)
    municipios: Mapped[str] = mapped_column(String(300))
    municipios_ids: Mapped[str | None] = mapped_column(String(300))
    total_validaciones: Mapped[int] = mapped_column(Integer, default=0)
    total_alertas: Mapped[int] = mapped_column(Integer, default=0)
    archivo: Mapped[str] = mapped_column(String(100))
    tamano: Mapped[int] = mapped_column(Integer, default=0)
    generado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    creado_en: Mapped[datetime] = mapped_column(DateTime, index=True)


class Bitacora(Base):
    """ART-10: trazabilidad de las operaciones del personal de la ASE."""
    __tablename__ = "bitacora"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), index=True)
    usuario_email: Mapped[str | None] = mapped_column(String(160))
    accion: Mapped[str] = mapped_column(String(120))
    modulo: Mapped[str] = mapped_column(String(30), index=True)
    detalle: Mapped[str | None] = mapped_column(String(500))
    resultado: Mapped[str] = mapped_column(String(10), default="ok", index=True)  # ok | denegado | error
    ip: Mapped[str | None] = mapped_column(String(45))
    creado_en: Mapped[datetime] = mapped_column(DateTime, index=True)
