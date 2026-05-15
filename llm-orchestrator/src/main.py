"""
LLM Orchestrator - FastAPI Application

Handles routing, CORS, authentication, and rate limiting.
Real query processing logic is added in subsequent implementation chunks.
"""

import asyncio
import asyncpg
import base64
import hashlib
import json
import re
import secrets
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from models import (
    ConversationHistoryResponse,
    ConversationListResponse,
    ConversationNotFoundError,
    ErrorResponse,
    HealthResponse,
    PatientSearchResult,
    QueryErrorResponse,
    QueryRequest,
    QueryResponse,
    UpdateConversationTitleRequest,
    format_sse,
)
from observability import (
    ObsLogTarget,
    clear_event_capture,
    clear_request_context,
    emit_event,
    emit_metric,
    get_captured_events,
    load_observability_config,
    set_conversation_id,
    set_request_context,
    start_event_capture,
    stage_timer_elapsed_ms,
    stage_timer_start,
)
from auth import UserPrincipal, get_current_user
from postgres_conversation_repo import PostgresConversationRepository
from services.conversation_service import ConversationService
from services.bedrock_service import BedrockService, BedrockServiceError
from services.mcp_service import MCPService, MCPServiceError
from services.query_router import QueryRouter, QueryRouterError
from services.rag_service import RAGService, RAGServiceError
from services.title_service import TitleService

# ── Constants ─────────────────────────────────────────────────────

VERSION = "0.1.0"

_CONV_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
_REQUEST_ID_HEADER = "X-Request-ID"
_TRACE_ID_HEADER = "X-Trace-ID"
_UNHANDLED_EXCEPTION_DIMENSION = "UnhandledException"
_OBS_DEBUG_EVENT_CAPTURE_LIMIT = 200
_KNOWN_QUERY_ERROR_CLASSES = frozenset({
    "BedrockServiceError",
    "RAGServiceError",
    "MCPServiceError",
    "QueryRouterError",
    "ServiceUnavailable",
    "ConversationNotFound",
})

# ── Logging ───────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("orchestrator")

# ── Rate Limiting ─────────────────────────────────────────────────


def _rate_limit_key(request: Request) -> str:
    """Key rate limits by user identity so token rotation does not reset a
    user's rate limit bucket.

    Extracts the sub claim from the unverified JWT payload and hashes it.
    Hashing prevents the sub value from appearing in slowapi log output.
    Falls back to IP for unauthenticated requests (e.g. /health) or any
    token that cannot be decoded.

    NOTE: The JWT payload is decoded WITHOUT signature verification here.
    This is intentional — full verification happens in get_current_user().
    The rate limit key only needs to be consistent per user; a forged sub
    can affect rate limit fairness but not access control.
    """
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        try:
            payload_b64 = auth_header[7:].split(".")[1]
            padding = "=" * (4 - len(payload_b64) % 4)
            payload = json.loads(base64.urlsafe_b64decode(payload_b64 + padding))
            sub = payload.get("sub")
            if sub:
                return hashlib.sha256(sub.encode()).hexdigest()
        except Exception:
            pass
    return get_remote_address(request)


limiter = Limiter(key_func=_rate_limit_key)


def _shared_query_key(request: Request) -> str:
    """Shared rate-limit key for /api/query and /api/query/stream.

    slowapi partitions buckets by route function name by default, which would
    give each endpoint its own 20/min window. Prefixing with a fixed namespace
    collapses both routes into one shared bucket so the combined cap is 20/min.
    """
    return f"shared_query:{_rate_limit_key(request)}"


def _resolve_request_id(request: Request) -> str:
    """Resolve request_id from headers, falling back to a generated value."""
    request_id = request.headers.get(_REQUEST_ID_HEADER) or request.headers.get(_TRACE_ID_HEADER)
    if request_id:
        return request_id
    return f"req_{secrets.token_hex(12)}"


def _debug_events_enabled(obs_config) -> bool:
    """Enable response debug events when OBS_LOG_TARGET includes response mode."""
    return obs_config.log_target in {
        ObsLogTarget.CONTAINER_AND_RESPONSE,
        ObsLogTarget.CLOUDWATCH_AND_RESPONSE,
        ObsLogTarget.CONTAINER_CLOUDWATCH_AND_RESPONSE,
    }


def _attach_debug_observability(
    content: dict,
    *,
    include_debug_events: bool,
) -> dict:
    if include_debug_events:
        content["debug_observability"] = get_captured_events()
    return content

# ── Startup / Lifespan ────────────────────────────────────────────


async def _cleanup_loop(app: FastAPI) -> None:
    """Evict expired conversations every 15 minutes."""
    while True:
        await asyncio.sleep(15 * 60)
        try:
            removed = await app.state.conversation_repo.cleanup_old_conversations()
            if removed:
                logger.info("Cleaned up %d expired conversation(s)", removed)
        except Exception as exc:
            # Log and continue — a transient DB error must not permanently kill
            # this task. The next iteration will retry in 15 minutes.
            logger.error("Conversation cleanup failed (will retry in 15 min): %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Validate environment before accepting traffic.

    Raises RuntimeError on misconfiguration so the container exits with
    a non-zero code and the deployment fails visibly rather than silently
    running without authentication.
    """
    # Initialize database schema if needed (one-time setup)
    from init_db_if_needed import init_db_if_needed
    try:
        await init_db_if_needed()
    except Exception as e:
        logger.warning(f"Could not auto-initialize database: {e}")
        logger.warning("Database schema may need manual initialization")

    cognito_region = os.getenv("COGNITO_REGION", "")
    cognito_pool_id = os.getenv("COGNITO_USER_POOL_ID", "")
    cognito_client_id = os.getenv("COGNITO_CLIENT_ID", "")

    if not all([cognito_region, cognito_pool_id, cognito_client_id]):
        raise RuntimeError(
            "Cognito configuration is incomplete. "
            "COGNITO_REGION, COGNITO_USER_POOL_ID, and COGNITO_CLIENT_ID must all be set."
        )

    logger.info(
        "Cognito JWT auth enabled (region=%s, pool=%s)",
        cognito_region,
        cognito_pool_id,
    )

    obs_config = load_observability_config(os.environ)
    app.state.observability_config = obs_config
    logger.info(
        "Observability config loaded (target=%s, sample_rate=%.2f, env=%s)",
        obs_config.log_target.value,
        obs_config.sample_rate,
        obs_config.environment,
    )

    aws_region = os.getenv("AWS_REGION", "us-east-1")
    bedrock_model_id = os.getenv("BEDROCK_MODEL_ID", "")
    bedrock_kb_id = os.getenv("BEDROCK_KB_ID", "")

    # Define placeholder patterns that indicate unconfigured credentials
    _PLACEHOLDER_PATTERNS = ["your_", "placeholder", "changeme", "example"]

    def _is_placeholder(value: str) -> bool:
        """Check if a credential value appears to be a placeholder."""
        if not value:
            return True
        value_lower = value.lower()
        return any(pattern in value_lower for pattern in _PLACEHOLDER_PATTERNS)

    # Validate that Bedrock config is present and not placeholders.
    # AWS credentials are NOT checked here — on ECS/Fargate the task role provides
    # credentials via IMDS; explicit key/secret env vars are absent by design.
    aws_configured = (
        bedrock_model_id
        and bedrock_kb_id
        and not _is_placeholder(bedrock_kb_id)
    )

    mcp_server_url = os.getenv("MCP_SERVER_URL", "http://mcp-server:8000")
    mcp_svc = MCPService(base_url=mcp_server_url, obs_config=obs_config)
    app.state.mcp_service = mcp_svc
    logger.info("MCP service configured (url=%s)", mcp_server_url)

    if aws_configured:
        try:
            bedrock_svc = BedrockService(
                region=aws_region,
                model_id=bedrock_model_id,
                obs_config=obs_config,
            )
            rag_svc = RAGService(region=aws_region, kb_id=bedrock_kb_id, obs_config=obs_config)
            app.state.query_router = QueryRouter(
                bedrock=bedrock_svc,
                rag=rag_svc,
                mcp=mcp_svc,
                obs_config=obs_config,
            )
            logger.info(
                "Query router initialized (model=%s, kb=%s, mcp=%s)",
                bedrock_model_id, bedrock_kb_id, mcp_server_url,
            )
            title_model_id = os.getenv("BEDROCK_TITLE_MODEL_ID", bedrock_model_id)
            title_bedrock_svc = BedrockService(
                region=aws_region,
                model_id=title_model_id,
                obs_config=obs_config,
            )
            app.state.title_service = TitleService(bedrock=title_bedrock_svc)
            logger.info("Title service initialized (model=%s)", title_model_id)
        except Exception as exc:
            logger.error("Failed to initialize query router: %s", exc)
            app.state.query_router = None
            app.state.title_service = None
            logger.warning("Query router initialization failed — query endpoint unavailable")
    else:
        app.state.query_router = None
        app.state.title_service = None
        if bedrock_model_id or bedrock_kb_id:
            logger.warning(
                "Bedrock configuration appears incomplete or contains placeholder values — "
                "query endpoint unavailable. "
                "Set BEDROCK_MODEL_ID and BEDROCK_KB_ID to real values. "
                "AWS credentials are provided automatically by the ECS task role on Fargate."
            )
        else:
            logger.info("BEDROCK_MODEL_ID or BEDROCK_KB_ID not set — query endpoint unavailable")

    user_db_url = os.getenv("USER_DB_URL", "")
    if not user_db_url:
        raise RuntimeError(
            "USER_DB_URL is required. "
            "Set it to the user_data PostgreSQL connection string."
        )

    _pool_min = int(os.getenv("DB_POOL_MIN_SIZE", "2"))
    _pool_max = int(os.getenv("DB_POOL_SIZE", "10"))
    _pool_timeout = int(os.getenv("DB_POOL_TIMEOUT", "30"))

    _db_retries = int(os.getenv("DB_CONNECT_RETRIES", "5"))
    _db_retry_delay = int(os.getenv("DB_CONNECT_RETRY_DELAY", "3"))
    db_pool = None
    for attempt in range(1, _db_retries + 1):
        try:
            db_pool = await asyncpg.create_pool(
                user_db_url,
                min_size=_pool_min,
                max_size=_pool_max,
                command_timeout=_pool_timeout,
            )
            break
        except Exception as exc:
            logger.warning(
                "DB connection attempt %d/%d failed: %s",
                attempt, _db_retries, exc,
            )
            if attempt == _db_retries:
                raise RuntimeError("USER_DB_URL is set but connection failed") from exc
            await asyncio.sleep(_db_retry_delay)

    app.state.db_pool = db_pool
    logger.info(
        "PostgreSQL pool connected (user_data, min=%d, max=%d, cmd_timeout=%ds)",
        _pool_min, _pool_max, _pool_timeout,
    )

    app.state.conversation_repo = PostgresConversationRepository(db_pool)
    logger.info("Conversation repo: PostgreSQL (persistent)")
    logger.info("LLM Orchestrator v%s starting on port 8080", VERSION)

    _cleanup_task = asyncio.create_task(_cleanup_loop(app))
    try:
        yield
    finally:
        _cleanup_task.cancel()
        try:
            await _cleanup_task
        except asyncio.CancelledError:
            pass
        await app.state.mcp_service.close()
        await db_pool.close()
        logger.info("PostgreSQL pool closed")

    logger.info("LLM Orchestrator shutting down")


# ── Application ───────────────────────────────────────────────────

app = FastAPI(
    title="LLM Orchestrator",
    version=VERSION,
    description="Routes queries between RAG (Bedrock KB) and MCP (database tools)",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.middleware("http")
async def observability_request_context_middleware(request: Request, call_next):
    """Attach request-scoped observability context for every HTTP request."""
    request_id = _resolve_request_id(request)
    set_request_context(request_id=request_id)
    start_event_capture(max_events=_OBS_DEBUG_EVENT_CAPTURE_LIMIT)
    try:
        response = await call_next(request)
        response.headers[_REQUEST_ID_HEADER] = request_id
        return response
    finally:
        clear_request_context()
        clear_event_capture()

# ── CORS ──────────────────────────────────────────────────────────

_cors_origins = [
    "http://localhost:3000",
    "http://localhost:5173",
    "http://localhost:4173",
    "http://localhost:8080"
]
if _frontend_url := os.getenv("FRONTEND_URL"):
    _cors_origins.append(_frontend_url)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", _REQUEST_ID_HEADER, _TRACE_ID_HEADER, "Cache-Control"],
    max_age=600,
)

# ── Exception Handlers ────────────────────────────────────────────


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = exc.errors()

    error_details = [
        {
            "field": ".".join(str(loc) for loc in err.get("loc", [])),
            "message": err.get("msg", "Invalid request"),
        }
        for err in errors
    ]

    return JSONResponse(
        status_code=422,
        content={"error": "Validation failed", "details": error_details},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    """Map HTTPException to the spec's {"error": "..."} response shape."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail},
    )


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler for unhandled exceptions.

    Ensures all error responses include proper CORS headers and follow the
    API spec's error response format. This prevents browsers from showing
    CORS errors when the actual issue is an internal server error.
    """
    logger.exception("Unhandled exception: %s", exc)
    return JSONResponse(status_code=500, content={"error": "Internal server error"})

# ── Dependencies ─────────────────────────────────────────────────


def get_db_pool(request: Request):
    """Return the asyncpg pool from app.state."""
    return request.app.state.db_pool


async def _provision_user(pool, cognito_sub: str) -> str:
    """Resolve or JIT-provision the internal users.id for a Cognito sub.

    Lookup: user_identities(provider='cognito', provider_user_id=sub).
    sub is the canonical identity key — immutable, never changes.

    First-login concurrency: pg_advisory_xact_lock serializes concurrent
    first-login requests for the same sub within the transaction. Two
    simultaneous first-logins both acquire the lock sequentially; the second
    finds the row inserted by the first and returns immediately. No duplicate
    users rows, no constraint violations.

    users.email is NULL for Cognito users — access tokens carry no email claim
    (see auth.py module docstring). Email can be populated via a separate
    profile update when needed.
    """
    async with pool.acquire() as conn:
        # Fast path: no transaction for returning users
        existing = await conn.fetchval(
            "SELECT user_id FROM user_identities "
            "WHERE provider = 'cognito' AND provider_user_id = $1",
            cognito_sub,
        )
        if existing is not None:
            return str(existing)

        async with conn.transaction():
            # Advisory lock on sub hash — serializes concurrent first-logins
            # for this sub only. Transaction-scoped: releases on commit/rollback.
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext($1))",
                f"provision:{cognito_sub}",
            )
            # Re-check after acquiring lock
            existing = await conn.fetchval(
                "SELECT user_id FROM user_identities "
                "WHERE provider = 'cognito' AND provider_user_id = $1",
                cognito_sub,
            )
            if existing is not None:
                return str(existing)

            user_id = await conn.fetchval(
                "INSERT INTO users DEFAULT VALUES RETURNING id"
            )
            await conn.execute(
                "INSERT INTO user_identities (user_id, provider, provider_user_id) "
                "VALUES ($1, 'cognito', $2)",
                user_id, cognito_sub,
            )
    return str(user_id)


async def get_resolved_user_id(
    user: UserPrincipal = Depends(get_current_user),
    db_pool=Depends(get_db_pool),
) -> str:
    """Resolve Cognito sub to internal users.id, JIT-provisioning on first login."""
    return await _provision_user(db_pool, user.sub)


def get_conversation_service(
    request: Request,
    user_id: str = Depends(get_resolved_user_id),
) -> ConversationService:
    """Build a per-request ConversationService bound to the authenticated user."""
    return ConversationService(
        repo=request.app.state.conversation_repo,
        user_id=user_id,
    )


# ── Routes ────────────────────────────────────────────────────────


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Monitoring"],
    summary="Health check — no authentication required",
)
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="healthy",
        version=VERSION,
        timestamp=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    )


# LEGACY: Not intended for active use. Retained for backward compatibility.
# Use POST /api/query/stream for all new integrations.
@app.post(
    "/api/query",
    response_model=QueryResponse,
    response_model_exclude_none=True,
    tags=["Queries"],
    responses={
        400: {"model": ErrorResponse, "description": "Bad request (e.g. invalid conversation_id format)"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        422: {"model": ErrorResponse, "description": "Validation error (e.g. empty or missing query)"},
        429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
        500: {"model": QueryErrorResponse, "description": "Internal server error"},
        502: {"model": QueryErrorResponse, "description": "Upstream service error"},
        503: {"model": ErrorResponse, "description": "Service unavailable"},
    },
)
@limiter.limit("20/minute", key_func=_shared_query_key)
async def query_endpoint(
    request: Request,
    body: QueryRequest,
    service: ConversationService = Depends(get_conversation_service),
) -> QueryResponse | JSONResponse:
    """Submit a query to the AI system (agentic routing via Bedrock tool_use)."""
    obs_config = getattr(
        request.app.state,
        "observability_config",
        load_observability_config(os.environ),
    )
    include_debug_events = _debug_events_enabled(obs_config)
    request_timer = stage_timer_start()

    emit_event(
        "orchestrator.query.request.started",
        fields={
            "stage": "query.request",
            "endpoint": "/api/query",
            "status": "started",
        },
        config=obs_config,
    )

    def _emit_query_completion(
        status: str,
        status_code: int,
        error_class: str | None = None,
    ) -> None:
        elapsed_ms = stage_timer_elapsed_ms(request_timer)
        event_fields = {
            "stage": "query.request",
            "endpoint": "/api/query",
            "status": status,
            "status_code": status_code,
            "duration_ms": round(elapsed_ms, 3),
        }
        metric_dimensions = {
            "stage": "query.request",
            "endpoint": "/api/query",
            "status": status,
        }
        if error_class:
            event_fields["error_class"] = error_class
            # Keep metric dimensions bounded: unknown exception classes are
            # grouped under a sentinel value instead of creating new time series.
            metric_dimensions["error_class"] = (
                error_class
                if error_class in _KNOWN_QUERY_ERROR_CLASSES
                else _UNHANDLED_EXCEPTION_DIMENSION
            )

        emit_event(
            "orchestrator.query.request.completed",
            fields=event_fields,
            level="error" if status == "error" else "info",
            config=obs_config,
        )
        emit_metric(
            "orchestrator.query.duration_ms",
            elapsed_ms,
            unit="Milliseconds",
            dimensions=metric_dimensions,
            fields={"status_code": status_code},
            config=obs_config,
        )

    router = request.app.state.query_router
    if router is None:
        _emit_query_completion("error", 503, error_class="ServiceUnavailable")
        return JSONResponse(
            status_code=503,
            content=_attach_debug_observability(
                {"error": "Query service is not configured"},
                include_debug_events=include_debug_events,
            ),
        )

    try:
        if body.conversation_id is None:
            conv_id = await service.create_conversation()
            history = []
        else:
            conv_id = body.conversation_id
            history = await service.get_history(conv_id)
    except ConversationNotFoundError:
        _emit_query_completion("error", 404, error_class="ConversationNotFound")
        return JSONResponse(
            status_code=404,
            content=_attach_debug_observability(
                {"error": "Conversation not found"},
                include_debug_events=include_debug_events,
            ),
        )
    set_conversation_id(conv_id)

    try:
        result = await router.process(body.query, history, user_id=service._user_id)
    except BedrockServiceError as exc:
        logger.error("Bedrock upstream error for conversation %s: %s", conv_id, exc)
        _emit_query_completion("error", 502, error_class="BedrockServiceError")
        return JSONResponse(
            status_code=502,
            content=_attach_debug_observability(
                {"error": "Upstream AI service error", "conversation_id": conv_id},
                include_debug_events=include_debug_events,
            ),
        )
    except RAGServiceError as exc:
        logger.error("RAG service error for conversation %s: %s", conv_id, exc)
        _emit_query_completion("error", 502, error_class="RAGServiceError")
        return JSONResponse(
            status_code=502,
            content=_attach_debug_observability(
                {"error": "Knowledge base retrieval error", "conversation_id": conv_id},
                include_debug_events=include_debug_events,
            ),
        )
    except MCPServiceError as exc:
        logger.error("MCP service error for conversation %s: %s", conv_id, exc)
        _emit_query_completion("error", 502, error_class="MCPServiceError")
        return JSONResponse(
            status_code=502,
            content=_attach_debug_observability(
                {"error": "Patient data service error", "conversation_id": conv_id},
                include_debug_events=include_debug_events,
            ),
        )
    except QueryRouterError as exc:
        logger.error("Query router error for conversation %s: %s", conv_id, exc)
        _emit_query_completion("error", 502, error_class="QueryRouterError")
        return JSONResponse(
            status_code=502,
            content=_attach_debug_observability(
                {"error": "Query routing failed", "conversation_id": conv_id},
                include_debug_events=include_debug_events,
            ),
        )
    except Exception as exc:
        logger.exception("Unexpected error during query for conversation %s", conv_id)
        _emit_query_completion("error", 500, error_class=type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content=_attach_debug_observability(
                {"error": "Internal server error", "conversation_id": conv_id},
                include_debug_events=include_debug_events,
            ),
        )

    # Persist the conversation with the new query and response.
    # Messages are added only after a successful response so failed queries
    # are not saved. Persistence failures are logged but do not suppress the
    # already-computed LLM response — the caller still receives a 200.
    result.conversation_id = conv_id
    try:
        await service.add_message(conv_id, "user", body.query)
        await service.add_message(
            conv_id,
            "assistant",
            result.response,
            sources=[s.model_dump() for s in result.sources],
        )
    except Exception as exc:
        logger.error(
            "Failed to persist messages for conversation %s: %s", conv_id, exc
        )

    _emit_query_completion("success", 200)
    if include_debug_events:
        result.debug_observability = get_captured_events()

    return result


@app.post(
    "/api/query/stream",
    response_model=None,
    tags=["Queries"],
    summary="Submit a query and receive an SSE stream",
    responses={
        200: {"description": "SSE stream: tool_start, tool_done, text_delta, sources, done, error"},
        400: {"model": ErrorResponse, "description": "Bad request (e.g. invalid conversation_id format)"},
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse, "description": "Validation error (e.g. empty or missing query)"},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
@limiter.limit("20/minute", key_func=_shared_query_key)
async def query_stream_endpoint(
    request: Request,
    body: QueryRequest,
    service: ConversationService = Depends(get_conversation_service),
) -> StreamingResponse | JSONResponse:
    obs_config = getattr(request.app.state, "observability_config", load_observability_config(os.environ))
    request_timer = stage_timer_start()
    emit_event(
        "orchestrator.query.request.started",
        fields={"stage": "query.request", "endpoint": "/api/query/stream", "status": "started"},
        config=obs_config,
    )

    def _emit_query_completion(status: str, status_code: int, error_class: str | None = None) -> None:
        elapsed_ms = stage_timer_elapsed_ms(request_timer)
        event_fields = {
            "stage": "query.request",
            "endpoint": "/api/query/stream",
            "status": status,
            "status_code": status_code,
            "duration_ms": round(elapsed_ms, 3),
        }
        metric_dimensions: dict = {
            "stage": "query.request",
            "endpoint": "/api/query/stream",
            "status": status,
        }
        if error_class:
            event_fields["error_class"] = error_class
            metric_dimensions["error_class"] = (
                error_class if error_class in _KNOWN_QUERY_ERROR_CLASSES
                else _UNHANDLED_EXCEPTION_DIMENSION
            )
        emit_event(
            "orchestrator.query.request.completed",
            fields=event_fields,
            level="error" if status == "error" else "info",
            config=obs_config,
        )
        emit_metric(
            "orchestrator.query.duration_ms",
            elapsed_ms,
            unit="Milliseconds",
            dimensions=metric_dimensions,
            config=obs_config,
        )

    # ── Pre-stream: failures return normal HTTP responses ──────────

    router = getattr(request.app.state, "query_router", None)
    if router is None:
        _emit_query_completion("error", 503, "ServiceUnavailable")
        return JSONResponse(status_code=503, content={"error": "Query service is not configured"})

    try:
        if body.conversation_id is None:
            conv_id = await service.create_conversation()
            history: list[dict] = []
        else:
            conv_id = body.conversation_id
            history = await service.get_history(conv_id)
    except ConversationNotFoundError:
        _emit_query_completion("error", 404, "ConversationNotFound")
        return JSONResponse(status_code=404, content={"error": "Conversation not found"})

    set_conversation_id(conv_id)

    # ── Streaming generator ────────────────────────────────────────

    async def event_generator():
        # D1: accumulate all text_delta chunks — what the user sees is what gets persisted
        full_text = ""
        current_sources: list[dict] = []
        message_saved = False

        try:
            async for event_type, data in router.process_stream(body.query, history, user_id=service._user_id):
                if event_type == "text_delta":
                    full_text += data["text"]
                if event_type == "sources":
                    current_sources = data["sources"]
                yield format_sse(event_type, data)

            # Persist both messages only after a successful stream — mirrors the
            # non-streaming endpoint's pattern so a failed stream never leaves a
            # dangling user message with no assistant response.
            try:
                await service.add_message(conv_id, "user", body.query)
                if full_text.strip():
                    await service.add_message(conv_id, "assistant", full_text, sources=current_sources)
                    message_saved = True
                else:
                    logger.warning(
                        "Stream for %s produced empty response — assistant message not persisted",
                        conv_id,
                    )
            except Exception as exc:
                logger.error("Failed to persist messages for %s: %s", conv_id, exc)

            # Generate title on first exchange only
            if body.conversation_id is None and message_saved:
                title_svc = getattr(request.app.state, "title_service", None)
                if title_svc is not None:
                    try:
                        title = await asyncio.wait_for(
                            title_svc.generate(body.query, full_text),
                            timeout=10.0,
                        )
                    except asyncio.TimeoutError:
                        logger.warning("Title generation timed out for %s — skipping", conv_id)
                        title = None
                    if title:
                        try:
                            await service.update_conversation_title(conv_id, title)
                        except Exception as exc:
                            logger.error(
                                "Failed to persist title for %s: %s", conv_id, exc
                            )
                        else:
                            yield format_sse("title", {
                                "conversation_id": conv_id,
                                "title": title,
                            })

            yield format_sse("done", {"conversation_id": conv_id, "message_saved": message_saved})
            _emit_query_completion("success", 200)

        except BedrockServiceError as exc:
            logger.error("Bedrock error during stream for %s: %s", conv_id, exc)
            yield format_sse("error", {
                "error": "Upstream AI service error",
                "error_class": "BedrockServiceError",
                "conversation_id": conv_id,
            })
            _emit_query_completion("error", 502, "BedrockServiceError")
        except MCPServiceError as exc:
            logger.error("MCP error during stream for %s: %s", conv_id, exc)
            yield format_sse("error", {
                "error": "Patient data service error",
                "error_class": "MCPServiceError",
                "conversation_id": conv_id,
            })
            _emit_query_completion("error", 502, "MCPServiceError")
        except RAGServiceError as exc:
            logger.error("RAG error during stream for %s: %s", conv_id, exc)
            yield format_sse("error", {
                "error": "Document search service error",
                "error_class": "RAGServiceError",
                "conversation_id": conv_id,
            })
            _emit_query_completion("error", 502, "RAGServiceError")
        except QueryRouterError as exc:
            logger.error("Router error during stream for %s: %s", conv_id, exc)
            yield format_sse("error", {
                "error": "Query routing failed",
                "error_class": "QueryRouterError",
                "conversation_id": conv_id,
            })
            _emit_query_completion("error", 502, "QueryRouterError")
        except Exception as exc:
            logger.exception("Unexpected stream error for %s", conv_id)
            yield format_sse("error", {
                "error": "Internal server error",
                "error_class": "InternalError",
                "conversation_id": conv_id,
            })
            _emit_query_completion("error", 500, type(exc).__name__)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            # X-Request-ID is set by observability_request_context_middleware
        },
    )


@app.get(
    "/api/conversation/{conversation_id}",
    response_model=ConversationHistoryResponse,
    tags=["Conversations"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid conversation_id format"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Conversation not found"},
        429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
    },
)
@limiter.limit("100/minute")
async def get_conversation(
    request: Request,
    conversation_id: str,
    service: ConversationService = Depends(get_conversation_service),
) -> ConversationHistoryResponse:
    """Retrieve conversation history by ID."""
    if not _CONV_ID_RE.match(conversation_id):
        raise HTTPException(status_code=400, detail="Invalid conversation_id format. Expected UUID.")
    try:
        messages = await service.get_history(conversation_id)
    except ConversationNotFoundError:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ConversationHistoryResponse(
        conversation_id=conversation_id,
        messages=messages,
        message_count=len(messages),
    )


@app.get(
    "/api/conversations",
    response_model=ConversationListResponse,
    tags=["Conversations"],
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
    },
)
@limiter.limit("100/minute")
async def list_conversations(
    request: Request,
    service: ConversationService = Depends(get_conversation_service),
) -> ConversationListResponse:
    """List all conversations owned by the authenticated user, sorted newest-first."""
    summaries = await service.list_conversations()
    return ConversationListResponse(
        conversations=summaries,
        count=len(summaries),
    )


@app.patch(
    "/api/conversation/{conversation_id}",
    status_code=204,
    tags=["Conversations"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid conversation_id format"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Conversation not found"},
        422: {"model": ErrorResponse, "description": "Validation error (e.g. empty or too-long title)"},
        429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
    },
)
@limiter.limit("100/minute")
async def update_conversation(
    request: Request,
    conversation_id: str,
    body: UpdateConversationTitleRequest,
    service: ConversationService = Depends(get_conversation_service),
) -> Response:
    """Update conversation title. Returns 404 for missing or cross-user conversations."""
    if not _CONV_ID_RE.match(conversation_id):
        raise HTTPException(status_code=400, detail="Invalid conversation_id format. Expected UUID.")
    try:
        await service.update_conversation_title(conversation_id, body.title)
    except ConversationNotFoundError:
        raise HTTPException(status_code=404, detail="Conversation not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(status_code=204)


@app.get(
    "/api/patients/search",
    response_model=list[PatientSearchResult],
    tags=["Patients"],
    responses={
        400: {"model": ErrorResponse, "description": "Missing or empty search query"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        502: {"model": ErrorResponse, "description": "Patient data service error"},
    },
)
async def search_patients(
    request: Request,
    q: str = "",
    limit: int = 20,
    _user: UserPrincipal = Depends(get_current_user),
) -> list[PatientSearchResult] | JSONResponse:
    """Search patients by name or MRN. Proxies to the MCP server."""
    if not q.strip():
        return JSONResponse(status_code=400, content={"error": "Search query is required"})

    mcp_svc: MCPService = request.app.state.mcp_service
    try:
        result = await mcp_svc.call_tool("search_patients", {"q": q, "limit": min(limit, 50)})
    except MCPServiceError as exc:
        logger.error("Patient search via MCP failed: %s", exc)
        return JSONResponse(status_code=502, content={"error": "Patient data service error"})

    return [PatientSearchResult(**item) for item in result]


@app.delete(
    "/api/conversation/{conversation_id}",
    status_code=204,
    tags=["Conversations"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid conversation_id format"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Conversation not found"},
        429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
    },
)
@limiter.limit("100/minute")
async def delete_conversation(
    request: Request,
    conversation_id: str,
    service: ConversationService = Depends(get_conversation_service),
) -> Response:
    """Delete a conversation and all its messages. Returns 404 for missing or cross-user conversations."""
    if not _CONV_ID_RE.match(conversation_id):
        raise HTTPException(status_code=400, detail="Invalid conversation_id format. Expected UUID.")
    try:
        await service.delete_conversation(conversation_id)
    except ConversationNotFoundError:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return Response(status_code=204)
