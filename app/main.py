import os
import time
import uuid
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from app.auth import clear_tenant_context, set_tenant_context
from app.cache import is_available as redis_available
from app.config import REDIS_URL
from app.db import close_pool, get_conn, init_db
from app.http_clients import close_all_clients
from app.logging_conf import get_logger, set_correlation_id, setup_logging
from app.routes import chat, dev, digest, games, settings, webhooks
from app.telemetry import setup_tracing

setup_logging(json_format=False)
logger = get_logger(__name__)

# Resolve static directory relative to this file
_STATIC_DIR = Path(__file__).parent.parent / "static"
if not _STATIC_DIR.exists():
    # Fallback for PyInstaller bundle
    _STATIC_DIR = Path(os.getcwd()) / "static"

SYNC_DURATION = Histogram("dashboard_sync_duration_seconds", "Sync job duration", ["job"])
LLM_TOKENS_USED = Counter("dashboard_llm_tokens_used_total", "LLM tokens used", ["model"])
CACHE_HITS = Counter("dashboard_cache_hits_total", "Cache hits", ["cache"])
CACHE_MISSES = Counter("dashboard_cache_misses_total", "Cache misses", ["cache"])
DB_QUERIES = Counter("dashboard_db_queries_total", "Database queries", ["operation"])
HTTP_REQUESTS = Counter("dashboard_http_requests_total", "HTTP requests", ["method", "endpoint", "status"])
REQUEST_LATENCY = Histogram(
    "dashboard_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"],
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # Initialize OpenTelemetry tracing
    setup_tracing(app)
    logger.info("Application started")

    # Auto-sync data on startup (for standalone/desktop mode)
    import asyncio

    async def initial_sync():
        await asyncio.sleep(1)  # Wait for app to be ready
        try:
            from app.services.games import sync_games
            from app.services.devfeed import sync_dev

            sync_games()
            sync_dev()
            logger.info("Initial data sync completed")
        except Exception:
            logger.warning("Initial sync failed")

    asyncio.create_task(initial_sync())

    yield
    close_all_clients()
    close_pool()
    logger.info("Application shutdown")


app = FastAPI(title="Personal Dashboard", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def correlation_middleware(request: Request, call_next):
    cid = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())[:8]
    set_correlation_id(cid)
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = cid
    return response


@app.middleware("http")
async def tenant_middleware(request: Request, call_next):
    """Extract tenant from Authorization header and set context for RLS."""
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header[7:]
        from app.auth import get_tenant_id_from_token

        tenant_id = get_tenant_id_from_token(token)
        if tenant_id:
            set_tenant_context(tenant_id)
    try:
        response = await call_next(request)
    finally:
        clear_tenant_context()
    return response


@app.middleware("http")
async def spa_fallback_middleware(request: Request, call_next):
    """Serve index.html for non-API paths that don't match any route."""
    response = await call_next(request)
    # If route not found (404) and it's a GET request for a non-API path, serve index.html
    if response.status_code == 404 and request.method == "GET":
        path = request.url.path
        if not (
            path.startswith(("/api/", "/static/", "/docs/", "/redoc/"))
            or path in ("/healthz", "/metrics", "/docs", "/redoc", "/openapi.json")
        ):
            index_path = os.path.join(str(_STATIC_DIR), "index.html")
            if os.path.exists(index_path):
                return FileResponse(index_path)
    return response


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start
    HTTP_REQUESTS.labels(method=request.method, endpoint=request.url.path, status=response.status_code).inc()
    REQUEST_LATENCY.labels(method=request.method, endpoint=request.url.path).observe(duration)
    return response


@app.get("/healthz")
def healthz():
    """Health check endpoint with dependency verification."""
    checks = {}
    overall = "healthy"

    # Database check
    try:
        conn = get_conn()
        conn.execute("SELECT 1").fetchone()
        conn.close()
        checks["database"] = "ok"
    except Exception as e:
        checks["database"] = f"error: {e}"
        overall = "unhealthy"

    # Redis check
    if REDIS_URL:
        if redis_available():
            checks["redis"] = "ok"
        else:
            checks["redis"] = "unavailable"
            overall = "degraded"
    else:
        checks["redis"] = "not configured"

    return {"status": overall, "checks": checks, "timestamp": time.time()}


@app.get("/metrics")
def metrics():
    """Prometheus metrics endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# Manually include auth routes (workaround for FastAPI 0.162.0 router inclusion bug)
from fastapi.routing import APIRoute

from app.routes import auth as auth_routes

for route in auth_routes.router.routes:
    if isinstance(route, APIRoute):
        # Create new route with prefix
        new_route = APIRoute(
            path="/api/auth" + route.path,
            endpoint=route.endpoint,
            methods=route.methods,
            name=route.name,
            include_in_schema=route.include_in_schema,
            response_class=route.response_class,
            status_code=route.status_code,
            tags=route.tags,
            dependencies=route.dependencies,
            summary=route.summary,
            description=route.description,
            response_description=route.response_description,
            responses=route.responses,
            deprecated=route.deprecated,
            operation_id=route.operation_id,
            response_model=route.response_model,
            response_model_include=route.response_model_include,
            response_model_exclude=route.response_model_exclude,
            response_model_by_alias=route.response_model_by_alias,
            response_model_exclude_unset=route.response_model_exclude_unset,
            response_model_exclude_defaults=route.response_model_exclude_defaults,
            response_model_exclude_none=route.response_model_exclude_none,
            openapi_extra=route.openapi_extra,
        )
        app.router.routes.append(new_route)

app.include_router(games.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(dev.router, prefix="/api")
app.include_router(digest.router, prefix="/api")
app.include_router(settings.router, prefix="/api")
app.include_router(webhooks.router)

app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")
