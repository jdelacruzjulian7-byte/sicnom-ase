import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from .api import router
from .auth_api import publico, router as auth_router
from .config import settings
from .dashboards_api import router as dashboards_router
from .database import SessionLocal
from .deps import usuario_actual
from .migraciones import migrar
from .modulos_api import router as modulos_router
from .models import Cfdi, Empleado, IntentoLogin, Proveedor, Usuario
from .padrones import reconstruir_todos
from .reportes_api import router as reportes_router
from .riesgo_api import router as riesgo_router
from .roles import sembrar_roles
from .roles_api import router as roles_router
from .seed import crear_admin_inicial, sembrar_municipios, verificar_configuracion

log = logging.getLogger(__name__)
PRODUCCION = settings.entorno == "produccion"


@asynccontextmanager
async def lifespan(app: FastAPI):
    migrar()
    with SessionLocal() as db:
        hay_usuarios = bool(db.scalar(select(func.count()).select_from(Usuario)))
        problemas = verificar_configuracion(hay_usuarios)
        if PRODUCCION and problemas:
            raise RuntimeError("Configuración insegura para producción: " + " ".join(problemas))
        for p in problemas:
            log.warning("Configuración: %s", p)
        try:
            sembrar_roles(db)
            sembrar_municipios(db)
            crear_admin_inicial(db)
        except IntegrityError:  # otro proceso arrancó al mismo tiempo y ya sembró los datos
            db.rollback()
        if db.scalar(select(func.count()).select_from(Cfdi)) and not db.scalar(select(func.count()).select_from(Empleado)) \
                and not db.scalar(select(func.count()).select_from(Proveedor)):
            reconstruir_todos(db)  # base creada antes de existir los padrones
        ayer = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)
        db.execute(delete(IntentoLogin).where(IntentoLogin.creado_en < ayer))
        db.commit()
    yield


app = FastAPI(title="SICNOM-ASE", version="0.8.0", lifespan=lifespan,
              docs_url=None if PRODUCCION else "/docs", redoc_url=None,
              openapi_url=None if PRODUCCION else "/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def cabeceras_de_seguridad(request, call_next):
    respuesta = await call_next(request)
    respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
    respuesta.headers.setdefault("X-Frame-Options", "DENY")
    respuesta.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/api"):
        respuesta.headers.setdefault("Cache-Control", "no-store")
    if settings.https:
        respuesta.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return respuesta


app.include_router(publico)  # login: único endpoint sin token
protegido = [Depends(usuario_actual)]
app.include_router(router, dependencies=protegido)
app.include_router(riesgo_router, dependencies=protegido)
app.include_router(modulos_router, dependencies=protegido)
app.include_router(dashboards_router, dependencies=protegido)
app.include_router(reportes_router)  # cada ruta exige sesión (usuario_actual)
app.include_router(auth_router)  # /auth/me, /usuarios (cada ruta pide su propio nivel de acceso)
app.include_router(roles_router)  # roles y permisos (solo administrador)


@app.get("/health")
def health():
    return {"status": "ok"}
