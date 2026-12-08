"""Datos iniciales: catálogo de municipios de Guerrero y primer administrador."""
import logging
import unicodedata

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .models import Municipio, Rol, Usuario
from .security import hash_password

log = logging.getLogger(__name__)

# Catálogo de los 85 municipios de Guerrero: (nombre, clave INEGI, región).
# - Claves INEGI 12001-12081: Catálogo Único de Claves de Áreas Geoestadísticas (INEGI).
# - Las Vigas, San Nicolás, Santa Cruz del Rincón y Ñuu Savi son de creación reciente (decreto 161 del Congreso
#   de Guerrero): su clave se deja vacía para capturarla desde el sistema con el dato oficial del INEGI.
# - Regiones: las 7 regiones oficiales de Guerrero (1 + 13 + 16 + 9 + 8 + 18 + 20 = 85). La región de San Nicolás
#   (Costa Chica) y de Santa Cruz del Rincón (Montaña) se infiere de los conteos oficiales por región.
_REGIONES = {
    "Acapulco": ["Acapulco de Juárez"],
    "Centro": ["Ahuacuotzingo", "Chilapa de Álvarez", "Chilpancingo de los Bravo", "Eduardo Neri",
               "General Heliodoro Castillo", "José Joaquín de Herrera", "Juan R. Escudero", "Leonardo Bravo",
               "Mártir de Cuilapan", "Mochitlán", "Quechultenango", "Tixtla de Guerrero", "Zitlala"],
    "Norte": ["Apaxtla", "Atenango del Río", "Buenavista de Cuéllar", "Cocula", "Copalillo", "Cuetzala del Progreso",
              "General Canuto A. Neri", "Huitzuco de los Figueroa", "Iguala de la Independencia",
              "Ixcateopan de Cuauhtémoc", "Pedro Ascencio Alquisiras", "Pilcaya", "Taxco de Alarcón", "Teloloapan",
              "Tepecoacuilco de Trujano", "Tetipac"],
    "Tierra Caliente": ["Ajuchitlán del Progreso", "Arcelia", "Coyuca de Catalán", "Cutzamala de Pinzón",
                        "Pungarabato", "San Miguel Totolapan", "Tlalchapa", "Tlapehuala", "Zirándaro"],
    "Costa Grande": ["Atoyac de Álvarez", "Benito Juárez", "Coahuayutla de José María Izazaga", "Coyuca de Benítez",
                     "La Unión de Isidoro Montes de Oca", "Petatlán", "Técpan de Galeana", "Zihuatanejo de Azueta"],
    "Costa Chica": ["Ayutla de los Libres", "Azoyú", "Copala", "Cuajinicuilapa", "Cuautepec", "Florencio Villarreal",
                    "Igualapa", "Juchitán", "Marquelia", "Ometepec", "San Luis Acatlán", "San Marcos", "Tecoanapa",
                    "Tlacoachistlahuaca", "Xochistlahuaca", "Las Vigas", "Ñuu Savi", "San Nicolás"],
    "Montaña": ["Acatepec", "Alcozauca de Guerrero", "Alpoyeca", "Atlamajalcingo del Monte", "Atlixtac",
                "Cochoapa el Grande", "Copanatoyac", "Cualác", "Huamuxtitlán", "Iliatenco", "Malinaltepec",
                "Metlatónoc", "Olinalá", "Tlacoapa", "Tlalixtaquilla de Maldonado", "Tlapa de Comonfort",
                "Xalpatláhuac", "Xochihuehuetlán", "Zapotitlán Tablas", "Santa Cruz del Rincón"],
}
_CLAVES_INEGI = {
    "Acapulco de Juárez": "12001", "Ahuacuotzingo": "12002", "Ajuchitlán del Progreso": "12003",
    "Alcozauca de Guerrero": "12004", "Alpoyeca": "12005", "Apaxtla": "12006", "Arcelia": "12007",
    "Atenango del Río": "12008", "Atlamajalcingo del Monte": "12009", "Atlixtac": "12010",
    "Atoyac de Álvarez": "12011", "Ayutla de los Libres": "12012", "Azoyú": "12013", "Benito Juárez": "12014",
    "Buenavista de Cuéllar": "12015", "Coahuayutla de José María Izazaga": "12016", "Cocula": "12017",
    "Copala": "12018", "Copalillo": "12019", "Copanatoyac": "12020", "Coyuca de Benítez": "12021",
    "Coyuca de Catalán": "12022", "Cuajinicuilapa": "12023", "Cualác": "12024", "Cuautepec": "12025",
    "Cuetzala del Progreso": "12026", "Cutzamala de Pinzón": "12027", "Chilapa de Álvarez": "12028",
    "Chilpancingo de los Bravo": "12029", "Florencio Villarreal": "12030", "General Canuto A. Neri": "12031",
    "General Heliodoro Castillo": "12032", "Huamuxtitlán": "12033", "Huitzuco de los Figueroa": "12034",
    "Iguala de la Independencia": "12035", "Igualapa": "12036", "Ixcateopan de Cuauhtémoc": "12037",
    "Zihuatanejo de Azueta": "12038", "Juan R. Escudero": "12039", "Leonardo Bravo": "12040",
    "Malinaltepec": "12041", "Mártir de Cuilapan": "12042", "Metlatónoc": "12043", "Mochitlán": "12044",
    "Olinalá": "12045", "Ometepec": "12046", "Pedro Ascencio Alquisiras": "12047", "Petatlán": "12048",
    "Pilcaya": "12049", "Pungarabato": "12050", "Quechultenango": "12051", "San Luis Acatlán": "12052",
    "San Marcos": "12053", "San Miguel Totolapan": "12054", "Taxco de Alarcón": "12055", "Tecoanapa": "12056",
    "Técpan de Galeana": "12057", "Teloloapan": "12058", "Tepecoacuilco de Trujano": "12059", "Tetipac": "12060",
    "Tixtla de Guerrero": "12061", "Tlacoachistlahuaca": "12062", "Tlacoapa": "12063", "Tlalchapa": "12064",
    "Tlalixtaquilla de Maldonado": "12065", "Tlapa de Comonfort": "12066", "Tlapehuala": "12067",
    "La Unión de Isidoro Montes de Oca": "12068", "Xalpatláhuac": "12069", "Xochihuehuetlán": "12070",
    "Xochistlahuaca": "12071", "Zapotitlán Tablas": "12072", "Zirándaro": "12073", "Zitlala": "12074",
    "Eduardo Neri": "12075", "Acatepec": "12076", "Marquelia": "12077", "Cochoapa el Grande": "12078",
    "José Joaquín de Herrera": "12079", "Juchitán": "12080", "Iliatenco": "12081",
}
CATALOGO = sorted(
    ((nombre, _CLAVES_INEGI.get(nombre), region) for region, lista in _REGIONES.items() for nombre in lista),
    key=lambda x: x[0],
)
MUNICIPIOS_GUERRERO = [n for n, _, _ in CATALOGO]


def _norm(texto: str) -> str:
    sin_acentos = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return sin_acentos.lower().strip()


def sembrar_municipios(db: Session) -> int:
    """Agrega los municipios que falten (sin duplicar, ignorando acentos y mayúsculas) y completa la clave
    INEGI y la región de los ya existentes cuando están vacías. Devuelve cuántos municipios agregó."""
    existentes = {_norm(m.nombre): m for m in db.scalars(select(Municipio))}
    claves_usadas = {m.clave_inegi for m in existentes.values() if m.clave_inegi}
    nuevos = 0
    for nombre, clave, region in CATALOGO:
        m = existentes.get(_norm(nombre))
        if m is None:
            db.add(Municipio(nombre=nombre, clave_inegi=clave, region=region))
            nuevos += 1
            continue
        if not m.region:
            m.region = region
        if clave and not m.clave_inegi and clave not in claves_usadas:
            m.clave_inegi = clave
    db.commit()
    return nuevos


def crear_admin_inicial(db: Session) -> bool:
    if db.scalar(select(func.count()).select_from(Usuario)):
        return False
    if not settings.admin_email or not settings.admin_password:
        log.warning("No hay usuarios y faltan ADMIN_EMAIL / ADMIN_PASSWORD: nadie podrá iniciar sesión.")
        return False
    rol = db.scalar(select(Rol).where(Rol.clave == "admin"))
    db.add(Usuario(nombre=settings.admin_nombre, email=settings.admin_email.strip().lower(),
                   rol="admin", rol_id=rol.id if rol else None, password_hash=hash_password(settings.admin_password)))
    db.commit()
    log.warning("Administrador inicial creado: %s. Cambia su contraseña al entrar.", settings.admin_email)
    return True


CLAVE_EJEMPLO = "cambia-esta-clave-en-produccion"
PASSWORD_EJEMPLO = "Cambia-esta-clave-123"


def verificar_configuracion(hay_usuarios: bool) -> list[str]:
    """Devuelve los problemas de configuración. En producción, cualquiera impide arrancar."""
    problemas = []
    if settings.secret_key == CLAVE_EJEMPLO or len(settings.secret_key) < 32:
        problemas.append("SECRET_KEY debe ser propia y de al menos 32 caracteres.")
    if not hay_usuarios and settings.admin_password == PASSWORD_EJEMPLO:
        problemas.append("ADMIN_PASSWORD usa la contraseña de ejemplo.")
    if not settings.https:
        problemas.append("HTTPS=false: en producción el sistema debe servirse por HTTPS.")
    if settings.sat_simulado:
        problemas.append("SAT_SIMULADO=true: en producción se debe consultar al SAT real.")
    return problemas
