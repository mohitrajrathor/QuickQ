"""Pure ASGI middlewares (safe with streaming/SSE responses)."""

import json
import logging
import re
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.core.logging_config import request_id_ctx
from app.core.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL

logger = logging.getLogger("quickq.access")

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_QUIET_PATHS = {"/health", "/ready", "/metrics"}
# Set by core/rate_limit.py so every response in a limited scope (errors too) carries X-RateLimit-*.
RATE_LIMIT_HEADERS_SCOPE_KEY = "quickq.rate_limit_headers"
# Chat widget endpoints may be rendered inside customer iframes.
_EMBEDDABLE_PREFIXES = (f"{settings.API_V1_STR}/chat/web/",)


def _incoming_request_id(scope: Scope) -> str:
    for name, value in scope.get("headers", []):
        if name == b"x-request-id":
            candidate = value.decode("latin-1")
            if _REQUEST_ID_RE.match(candidate):
                return candidate
    return uuid.uuid4().hex


def _route_template(scope: Scope) -> str:
    """Path template (e.g. /api/v1/chat/{chatbot_id}) to keep metric label cardinality low.
    FastAPI >= 0.140 keeps included-router prefixes in its effective route context."""
    fastapi_scope = scope.get("fastapi")
    context = fastapi_scope.get("effective_route_context") if isinstance(fastapi_scope, dict) else None
    path = getattr(context, "path", None) or getattr(scope.get("route"), "path", None)
    return path or "unmatched"


class RequestContextMiddleware:
    """Assigns X-Request-ID, records Prometheus HTTP metrics and writes one access log line."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _incoming_request_id(scope)
        token = request_id_ctx.set(request_id)
        start = time.perf_counter()
        status_holder = {"code": 500}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["code"] = message["status"]
                status_holder["started"] = True
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["X-Process-Time"] = f"{(time.perf_counter() - start) * 1000:.2f}ms"
                for name, value in scope.get(RATE_LIMIT_HEADERS_SCOPE_KEY, {}).items():
                    headers.setdefault(name, value)
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            logger.exception("Unhandled error", extra={"path": scope.get("path")})
            if status_holder.get("started"):
                raise
            await _send_internal_error(send_wrapper, request_id)
        finally:
            self._observe(scope, status_holder["code"], time.perf_counter() - start)
            request_id_ctx.reset(token)

    @staticmethod
    def _observe(scope: Scope, status_code: int, duration: float) -> None:
        method = scope.get("method", "GET")
        route = _route_template(scope)
        HTTP_REQUESTS_TOTAL.labels(method=method, route=route, status=str(status_code)).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(method=method, route=route).observe(duration)
        if scope.get("path") in _QUIET_PATHS:
            return
        logger.info(
            "request",
            extra={
                "method": method,
                "path": scope.get("path"),
                "route": route,
                "status": status_code,
                "duration_ms": round(duration * 1000, 2),
            },
        )


async def _send_internal_error(send: Send, request_id: str) -> None:
    body = json.dumps({"detail": "Internal server error", "request_id": request_id}).encode("utf-8")
    await send({
        "type": "http.response.start",
        "status": 500,
        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
    })
    await send({"type": "http.response.body", "body": body})


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        embeddable = scope.get("path", "").startswith(_EMBEDDABLE_PREFIXES)

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                _apply_security_headers(MutableHeaders(scope=message), embeddable)
            await send(message)

        await self.app(scope, receive, send_wrapper)


def _apply_security_headers(headers: MutableHeaders, embeddable: bool) -> None:
    headers.setdefault("X-Content-Type-Options", "nosniff")
    headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    headers.setdefault("Cross-Origin-Resource-Policy", "cross-origin")
    if not embeddable:
        headers.setdefault("X-Frame-Options", "DENY")
    if settings.is_production:
        headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
