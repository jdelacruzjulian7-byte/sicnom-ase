from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg2://sicnom:sicnom@db:5432/sicnom"
    redis_url: str = "redis://redis:6379/0"
    sat_url: str = "https://consultaqr.facturaelectronica.sat.gob.mx/ConsultaCFDIService.svc"
    sat_timeout: int = 20
    secret_key: str = "cambia-esta-clave-en-produccion"
    token_horas: int = 8
    admin_email: str = ""
    admin_password: str = ""
    admin_nombre: str = "Administrador"
    entorno: str = "desarrollo"  # desarrollo | produccion
    cors_origins: str = "http://localhost:5173"
    https: bool = False
    max_xml_bytes: int = 2_000_000
    max_archivos_carga: int = 1000
    max_csv_bytes: int = 50_000_000
    login_max_intentos: int = 5
    login_max_por_ip: int = 20
    login_ventana_min: int = 15
    max_carga_bytes: int = 200_000_000
    reportes_dir: str = "reportes_generados"
    sat_reintentos: int = 3
    sat_simulado: bool = False  # modo demostración: no consulta al SAT real

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
