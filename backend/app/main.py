import asyncio
import hmac
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func, update
from sqlalchemy.exc import SQLAlchemyError

import app.models  # noqa: F401  (registers SQLModel metadata)
from app.api.deps import maintenance_guard
from app.api.routes.admin import router as admin_router
from app.api.routes.api_keys import router as api_keys_router
from app.api.routes.auth import router as auth_router
from app.api.routes.chat import router as chat_router
from app.api.routes.chatbots import router as chatbots_router
from app.api.routes.documents import router as documents_router
from app.api.routes.eval import router as eval_router
from app.core import health
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.logging_config import configure_logging
from app.core.metrics import render_metrics
from app.core.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from app.models.user import User

configure_logging()
logger = logging.getLogger("quickq")


async def promote_bootstrap_admins() -> None:
    """Grant admin to existing users listed in ADMIN_EMAILS. Never blocks startup."""
    if not settings.ADMIN_EMAILS:
        return
    try:
        async with AsyncSessionLocal() as session:
            statement = (
                update(User)
                .where(func.lower(User.email).in_(settings.ADMIN_EMAILS), User.is_admin == False)  # noqa: E712
                .values(is_admin=True)
            )
            result = await session.execute(statement)
            await session.commit()
        if result.rowcount:
            logger.info("Promoted bootstrap admins", extra={"count": result.rowcount})
    except (SQLAlchemyError, OSError):
        logger.warning("Could not promote bootstrap admins (database unavailable?)", exc_info=True)


def _warm_models() -> None:
    try:
        from app.services.guardrails.classifier import get_guardrails_classifier
        from app.services.ingestion.embedder import get_embedder

        get_embedder().embed_query("warmup")
        get_guardrails_classifier().is_safe("warmup")
        from app.services.rag.reranker import load_reranker

        load_reranker()
        logger.info("Models warmed up")
    except Exception:
        logger.warning("Model warmup failed; models will load on first use", exc_info=True)


def _setup_tracing(application: FastAPI) -> None:
    if not settings.OTEL_ENABLED:
        return
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    except ImportError:
        logger.warning("OTEL_ENABLED=true but opentelemetry-instrumentation-fastapi is not installed")
        return
    FastAPIInstrumentor.instrument_app(application, excluded_urls="health,ready,metrics")


@asynccontextmanager
async def lifespan(application: FastAPI):
    # Schema is managed by Alembic (`alembic upgrade head`), never create_all here.
    logger.info("Starting QuickQ API", extra={"environment": settings.ENVIRONMENT, "version": settings.VERSION})
    await promote_bootstrap_admins()
    warmup = None
    if settings.WARMUP_MODELS and settings.ENVIRONMENT != "testing":
        warmup = asyncio.create_task(asyncio.to_thread(_warm_models))
    yield
    if warmup and not warmup.done():
        warmup.cancel()


app = FastAPI(
    title=f"{settings.PROJECT_NAME} API",
    version=settings.VERSION,
    description="Multi-tenant RAG chatbot platform: ingestion, hybrid retrieval, agentic RAG, guardrails.",
    openapi_url=f"{settings.API_V1_STR}/openapi.json" if settings.docs_enabled else None,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    debug=settings.DEBUG,
    lifespan=lifespan,
)
_setup_tracing(app)

# Middleware order: the last added is outermost. CORS wraps everything so even error
# responses carry CORS headers; RequestContext is innermost and turns crashes into JSON 500s.
app.add_middleware(RequestContextMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Request-ID"],
    expose_headers=["X-Request-ID", "Retry-After", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
    max_age=600,
)


_guarded = [Depends(maintenance_guard)]
api = settings.API_V1_STR
app.include_router(auth_router, prefix=f"{api}/auth", tags=["Auth"])
app.include_router(chatbots_router, prefix=f"{api}/chatbots", tags=["Chatbots"], dependencies=_guarded)
app.include_router(api_keys_router, prefix=f"{api}/chatbots", tags=["API Keys"], dependencies=_guarded)
app.include_router(documents_router, prefix=f"{api}/chatbots", tags=["Documents"], dependencies=_guarded)
app.include_router(eval_router, prefix=f"{api}/chatbots", tags=["Evaluation"], dependencies=_guarded)
app.include_router(chat_router, prefix=f"{api}/chat", tags=["Chat"], dependencies=_guarded)
app.include_router(admin_router, prefix=f"{api}/admin", tags=["Admin"])


@app.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    """Liveness: the process is up. Does not touch dependencies."""
    return {"status": "ok", "project": settings.PROJECT_NAME, "version": settings.VERSION}


@app.get("/ready", tags=["Health"])
async def readiness_check() -> JSONResponse:
    """Readiness: database and Redis reachable."""
    checks = {"db": await health.check_db(), "redis": await health.check_redis()}
    ready = all(value == "ok" for value in checks.values())
    return JSONResponse(status_code=200 if ready else 503, content={"status": "ok" if ready else "degraded", **checks})


@app.get("/metrics", include_in_schema=False)
async def metrics(authorization: str | None = Header(default=None)) -> Response:
    if not settings.METRICS_ENABLED:
        raise HTTPException(status_code=404)
    if settings.METRICS_TOKEN and not hmac.compare_digest(authorization or "", f"Bearer {settings.METRICS_TOKEN}"):
        raise HTTPException(status_code=401, detail="Metrics token required")
    body, content_type = render_metrics()
    return Response(content=body, media_type=content_type)
