"""
apps/api/main.py
FastAPI application entry point.
"""

import structlog
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from config.settings import settings

log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    from db.database import check_db_health
    health = await check_db_health()
    log.info("startup", db=health.get("database"), postgis=health.get("postgis_version"))
    yield
    log.info("shutdown")


app = FastAPI(
    title="PropAI API",
    description="Satellite crop survey and land audit system for Madhya Pradesh",
    version=settings.app_version,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

if settings.PROMETHEUS_ENABLED:
    Instrumentator().instrument(app).expose(app, endpoint="/metrics")

# Import and register routers
from apps.api.routers.khasra  import router as khasra_router
from apps.api.routers.survey  import router as survey_router
from apps.api.routers.audit   import router as audit_router
from apps.api.routers.report  import router as report_router
from apps.api.routers.admin   import router as admin_router

p = settings.api_prefix
app.include_router(khasra_router, prefix=f"{p}/khasra",  tags=["Khasra"])
app.include_router(survey_router, prefix=f"{p}/survey",  tags=["Survey"])
app.include_router(audit_router,  prefix=f"{p}/audit",   tags=["Audit"])
app.include_router(report_router, prefix=f"{p}/reports", tags=["Reports"])
app.include_router(admin_router,  prefix=f"{p}/admin",   tags=["Admin"])


@app.get("/", tags=["Health"])
async def root():
    return {"service": "PropAI", "version": settings.app_version}


@app.get("/health", tags=["Health"])
async def health():
    from db.database import check_db_health
    db = await check_db_health()
    return {"status": "ok", "service": "PropAI", "env": settings.app_env, "db": db}
