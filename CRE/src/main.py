from contextlib import asynccontextmanager
import logging
import time
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from src.api.v1.health import router as health_router
from src.api.v1.router import api_v1_router
from src.core.config import settings

# Configure structured logging
logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("cortex-service")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing Appfasia CRE (cortex-service) in %s mode", settings.ENVIRONMENT)
    # Ensure static and uploads directories exist
    settings.STATIC_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    # Ensure database schema is synchronized
    try:
        from sqlalchemy import inspect as sa_inspect, text
        import src.models  # noqa: F401
        from src.db.base import Base
        from src.db.session import engine

        is_sqlite = str(engine.url).startswith("sqlite")
        async with engine.begin() as conn:
            if not is_sqlite:
                await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await conn.run_sync(Base.metadata.create_all)

            def _sync_missing_columns(sync_conn):
                inspector = sa_inspect(sync_conn)
                if "patients_state" in inspector.get_table_names():
                    existing_cols = {
                        c["name"] for c in inspector.get_columns("patients_state")
                    }
                    col_type = "JSON" if is_sqlite else "JSONB"
                    default_expr = "'[]'" if is_sqlite else "'[]'::jsonb"
                    if "pending_context_tags" not in existing_cols:
                        sync_conn.execute(
                            text(
                                f"ALTER TABLE patients_state ADD COLUMN pending_context_tags {col_type} DEFAULT {default_expr} NOT NULL"
                            )
                        )
                    if "pending_milestones" not in existing_cols:
                        sync_conn.execute(
                            text(
                                f"ALTER TABLE patients_state ADD COLUMN pending_milestones {col_type} DEFAULT {default_expr} NOT NULL"
                            )
                        )

            await conn.run_sync(_sync_missing_columns)
        logger.info("Database schema synchronized successfully")
    except Exception as db_err:
        logger.warning("Could not synchronize database schema on startup: %s", db_err)
    yield
    logger.info("Shutting down Appfasia CRE (cortex-service)")


app = FastAPI(
    title=settings.PROJECT_NAME,
    description=(
        "Appfasia Beta - Clinical Reasoning Engine (CRE). "
        "Plano de Control y Terapeuta Fonoaudiologico Virtual."
    ),
    version=settings.VERSION,
    docs_url=None if settings.ENVIRONMENT.strip().lower() == "production" else "/docs",
    redoc_url=None if settings.ENVIRONMENT.strip().lower() == "production" else "/redoc",
    openapi_url=None if settings.ENVIRONMENT.strip().lower() == "production" else "/openapi.json",
    lifespan=lifespan,
)

# Explicit CORS allowlist (no wildcard origin with credentials)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Patient-Id"],
)


@app.middleware("http")
async def log_requests_middleware(request: Request, call_next):
    start_time = time.perf_counter()
    try:
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.info(
            "HTTP %s %s -> %s (%.2fms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response
    except Exception as exc:
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.error(
            "HTTP %s %s FAILED after %.2fms: %s",
            request.method,
            request.url.path,
            duration_ms,
            exc,
            exc_info=True,
        )
        raise exc


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    origin = request.headers.get("origin")
    cors_headers = {}
    if origin and origin in settings.CORS_ORIGINS:
        cors_headers["Access-Control-Allow-Origin"] = origin
        cors_headers["Access-Control-Allow-Credentials"] = "true"
        cors_headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-Patient-Id"
        cors_headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"

    # Only catch unhandled non-HTTP exceptions
    if isinstance(exc, StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=cors_headers,
        )
    logger.error("Unhandled server exception: %s", exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error occurred while processing request."},
        headers=cors_headers,
    )

# Top-level Health check for containers and load balancers
app.include_router(health_router)

# Versioned API routes
app.include_router(api_v1_router, prefix=settings.API_V1_STR)

# Mount public static stimulus assets (recordings in /uploads are served via authenticated audio endpoint)
settings.STATIC_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/assets", StaticFiles(directory=str(settings.STATIC_ASSETS_DIR)), name="assets")


@app.get("/", tags=["Root"])
def root():
    return {
        "service": settings.PROJECT_NAME,
        "status": "operational",
        "documentation": "/docs",
        "api_v1": settings.API_V1_STR,
    }
