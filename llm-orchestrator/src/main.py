"""
LLM Orchestrator - FastAPI Application

Handles routing, CORS, authentication, and rate limiting.
Real query processing logic is added in subsequent implementation chunks.
"""

import asyncio
import re
import secrets
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from conversation_manager import ConversationManager
from models import (
    ConversationHistoryResponse,
    ErrorResponse,
    HealthResponse,
    QueryErrorResponse,
    QueryRequest,
    QueryResponse,
)
from services.bedrock_service import BedrockService, BedrockServiceError
from services.mcp_service import MCPService, MCPServiceError
from services.query_router import QueryRouter, QueryRouterError
from services.rag_service import RAGService, RAGServiceError

# ── Constants ─────────────────────────────────────────────────────

VERSION = "0.1.0"

_CONV_ID_RE = re.compile(r"^conv_[a-z0-9]{12}$")

# ── Logging ───────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("orchestrator")

# ── Rate Limiting ─────────────────────────────────────────────────


def _rate_limit_key(request: Request) -> str:
    """Key rate limits by API key so each caller gets its own budget.
    Falls back to IP for unauthenticated requests (e.g. /health)."""
    return request.headers.get("X-API-Key") or get_remote_address(request)


limiter = Limiter(key_func=_rate_limit_key)

conversation_manager = ConversationManager()

# ── Startup / Lifespan ────────────────────────────────────────────


async def _cleanup_loop() -> None:
    """Evict expired conversations every 15 minutes."""
    while True:
        await asyncio.sleep(15 * 60)
        removed = conversation_manager.cleanup_old_conversations()
        if removed:
            logger.info("Cleaned up %d expired conversation(s)", removed)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Validate environment before accepting traffic.

    Raises RuntimeError on misconfiguration so the container exits with
    a non-zero code and the deployment fails visibly rather than silently
    running without authentication.
    """
    dev_mode = os.getenv("DEV_MODE", "").lower() == "true"
    api_key = os.getenv("API_KEY", "")

    if not dev_mode and not api_key:
        raise RuntimeError(
            "API_KEY environment variable is not set. "
            "Set API_KEY to a secret value, or set DEV_MODE=true to "
            "explicitly bypass authentication for local development. "
            "Generate a key with: openssl rand -hex 32"
        )

    if dev_mode:
        logger.warning("=" * 60)
        logger.warning("WARNING: DEV_MODE=true — authentication is DISABLED")
        logger.warning("Never run with DEV_MODE=true in staging or production.")
        logger.warning("=" * 60)
    else:
        logger.info("Authentication enabled. API key configured.")

    aws_region = os.getenv("AWS_REGION", "us-east-1")
    bedrock_model_id = os.getenv("BEDROCK_MODEL_ID", "")
    bedrock_kb_id = os.getenv("BEDROCK_KB_ID", "")
    aws_access_key = os.getenv("AWS_ACCESS_KEY_ID", "")
    aws_secret_key = os.getenv("AWS_SECRET_ACCESS_KEY", "")

    # Define placeholder patterns that indicate unconfigured credentials
    _PLACEHOLDER_PATTERNS = ["your_", "placeholder", "changeme", "example"]

    def _is_placeholder(value: str) -> bool:
        """Check if a credential value appears to be a placeholder."""
        if not value:
            return True
        value_lower = value.lower()
        return any(pattern in value_lower for pattern in _PLACEHOLDER_PATTERNS)

    # Validate that all required AWS credentials are present and not placeholders
    aws_configured = (
        bedrock_model_id
        and bedrock_kb_id
        and not _is_placeholder(bedrock_kb_id)
        and not _is_placeholder(aws_access_key)
        and not _is_placeholder(aws_secret_key)
    )

    mcp_server_url = os.getenv("MCP_SERVER_URL", "http://mcp-server:8000")
    mcp_svc = MCPService(base_url=mcp_server_url)
    app.state.mcp_service = mcp_svc
    logger.info("MCP service configured (url=%s)", mcp_server_url)

    if aws_configured:
        try:
            bedrock_svc = BedrockService(region=aws_region, model_id=bedrock_model_id)
            rag_svc = RAGService(region=aws_region, kb_id=bedrock_kb_id)
            app.state.query_router = QueryRouter(bedrock=bedrock_svc, rag=rag_svc, mcp=mcp_svc)
            logger.info(
                "Query router initialized (model=%s, kb=%s, mcp=%s)",
                bedrock_model_id, bedrock_kb_id, mcp_server_url,
            )
        except Exception as exc:
            logger.error("Failed to initialize query router: %s", exc)
            app.state.query_router = None
            logger.warning("Query router initialization failed — query endpoint unavailable")
    else:
        app.state.query_router = None
        if bedrock_model_id or bedrock_kb_id:
            logger.warning(
                "AWS credentials appear to be placeholder values — query endpoint unavailable. "
                "Set AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, and BEDROCK_KB_ID to real values, "
                "or leave BEDROCK_MODEL_ID and BEDROCK_KB_ID empty to skip RAG initialization."
            )
        else:
            logger.info("BEDROCK_MODEL_ID or BEDROCK_KB_ID not set — query endpoint unavailable")

    logger.info("LLM Orchestrator v%s starting on port 8080", VERSION)

    _cleanup_task = asyncio.create_task(_cleanup_loop())
    try:
        yield
    finally:
        _cleanup_task.cancel()
        try:
            await _cleanup_task
        except asyncio.CancelledError:
            pass
        await app.state.mcp_service.close()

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
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key"],
    max_age=600,
)

# ── Exception Handlers ────────────────────────────────────────────


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Convert Pydantic's 422 validation errors to 400 to match the API spec."""
    errors = exc.errors()

    error_details = [
        {
            "field": ".".join(str(loc) for loc in err.get("loc", [])),
            "message": err.get("msg", "Invalid request"),
        }
        for err in errors
    ]

    return JSONResponse(
        status_code=400,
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
    content: dict = {"error": "Internal server error"}
    if os.getenv("DEV_MODE", "").lower() == "true":
        content["debug"] = {
            "exception_type": type(exc).__name__,
            "exception_message": str(exc),
        }
    return JSONResponse(status_code=500, content=content)

# ── Auth Dependency ───────────────────────────────────────────────


async def require_api_key(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> None:
    """FastAPI dependency that enforces API key authentication.

    Bypassed entirely when DEV_MODE=true. The alias is required because
    FastAPI normalizes header names to snake_case by default.
    """
    if os.getenv("DEV_MODE", "").lower() == "true":
        return
    expected = os.getenv("API_KEY", "")
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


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


@app.post(
    "/api/query",
    response_model=QueryResponse,
    tags=["Queries"],
    responses={
        400: {"model": ErrorResponse, "description": "Bad request"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
        500: {"model": QueryErrorResponse, "description": "Internal server error"},
        502: {"model": QueryErrorResponse, "description": "Upstream service error"},
        503: {"model": ErrorResponse, "description": "Service unavailable"},
    },
)
@limiter.limit("20/minute")
async def query_endpoint(
    request: Request,
    body: QueryRequest,
    _: None = Depends(require_api_key),
) -> QueryResponse | JSONResponse:
    """Submit a query to the AI system (agentic routing via Bedrock tool_use)."""
    router = request.app.state.query_router
    if router is None:
        raise HTTPException(status_code=503, detail="Query service is not configured")

    conv_id = body.conversation_id or conversation_manager.create_conversation()

    try:
        history = conversation_manager.get_history(conv_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Conversation not found")

    try:
        result = await router.process(body.query, history)
    except BedrockServiceError:
        logger.error("Bedrock upstream error for conversation %s", conv_id)
        return JSONResponse(
            status_code=502,
            content={"error": "Upstream AI service error", "conversation_id": conv_id},
        )
    except RAGServiceError as exc:
        logger.error("RAG service error for conversation %s: %s", conv_id, exc)
        return JSONResponse(
            status_code=502,
            content={"error": "Knowledge base retrieval error", "conversation_id": conv_id},
        )
    except MCPServiceError as exc:
        logger.error("MCP service error for conversation %s: %s", conv_id, exc)
        return JSONResponse(
            status_code=502,
            content={"error": "Patient data service error", "conversation_id": conv_id},
        )
    except QueryRouterError as exc:
        logger.error("Query router error for conversation %s: %s", conv_id, exc)
        return JSONResponse(
            status_code=502,
            content={"error": "Query routing failed", "conversation_id": conv_id},
        )
    except Exception as exc:
        logger.exception("Unexpected error during query for conversation %s", conv_id)
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error", "conversation_id": conv_id},
        )

    # Persist the conversation with the new query and response
    # Note that the request is added only after a successful 
    # response from the router so we dont save failed queries
    result.conversation_id = conv_id
    conversation_manager.add_message(conv_id, "user", body.query)
    conversation_manager.add_message(
        conv_id,
        "assistant",
        result.response,
        sources=[s.model_dump() for s in result.sources],
    )

    return result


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
@limiter.limit("20/minute")
async def get_conversation(
    request: Request,
    conversation_id: str,
    _: None = Depends(require_api_key),
) -> ConversationHistoryResponse:
    """Retrieve conversation history by ID."""
    if not _CONV_ID_RE.match(conversation_id):
        raise HTTPException(status_code=400, detail="Invalid conversation_id format. Expected format: conv_<12 hexadecimal characters>")
    try:
        messages = conversation_manager.get_history(conversation_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ConversationHistoryResponse(
        conversation_id=conversation_id,
        messages=messages,
        message_count=len(messages),
    )
