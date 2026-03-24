"""
MCP Server - FastAPI Entry Point

This is the main application that:
1. Initializes the FastAPI app
2. Sets up database connection pooling
3. Registers MCP tool endpoints
4. Provides health check and monitoring endpoints
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import uvicorn
from pathlib import Path
import yaml

from core.config import settings
from core.db_utils import init_db, close_db, test_connection, get_pool_stats
from core.audit import log_system_event

# Import tool routers
from tools.get_patients_by_age import tool as age_tool
from tools.get_patient_full_info import tool as full_info_tool

# VA-specific tools
from tools.search_veterans_by_exposure import tool as search_exposure_tool
from tools.get_patient_sc_disabilities import tool as sc_disabilities_tool
from tools.find_high_priority_veterans_overdue import tool as overdue_veterans_tool
from tools.check_presumptive_eligibility import tool as presumptive_tool
from tools.get_sc_determination_queue import tool as sc_queue_tool
from tools.get_sc_clinical_reminders import tool as sc_reminders_tool
from tools.search_veterans_by_condition_exposure import tool as condition_exposure_tool
from tools.get_veteran_military_summary import tool as military_summary_tool


# ============================================================
# Application Lifecycle
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifecycle manager.

    This runs when the app starts and stops.
    - Startup: Initialize database connection pool
    - Shutdown: Close database connections gracefully
    """
    # Startup
    log_system_event("app_startup", {"environment": settings.ENVIRONMENT})
    print(f"🚀 MCP Server starting in {settings.ENVIRONMENT} mode...")

    try:
        # Initialize database connection pool
        await init_db()
        print("✅ Database connection pool initialized")

        # Test database connectivity
        if await test_connection():
            print("✅ Database connection test successful")
        else:
            print("⚠️  Database connection test failed")

    except Exception as e:
        print(f"❌ Startup error: {e}")
        raise

    yield  # Application runs here

    # Shutdown
    log_system_event("app_shutdown", {"environment": settings.ENVIRONMENT})
    print("🛑 MCP Server shutting down...")
    await close_db()
    print("✅ Database connections closed")


# ============================================================
# FastAPI Application
# ============================================================

app = FastAPI(
    title="MCP Server - VA Healthcare",
    description="Model Context Protocol server providing safe access to patient data",
    version="1.0.0",
    lifespan=lifespan
)

# Enable CORS for frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# Health Check & Monitoring Endpoints
# ============================================================

@app.get("/health")
async def health_check():
    """
    Health check endpoint for load balancers and monitoring.

    Returns:
        dict: Health status and database connectivity
    """
    db_healthy = await test_connection()

    return {
        "status": "healthy" if db_healthy else "degraded",
        "environment": settings.ENVIRONMENT,
        "database": "connected" if db_healthy else "disconnected"
    }


@app.get("/metrics")
async def metrics():
    """
    Connection pool metrics for monitoring.

    Returns:
        dict: Current pool statistics
    """
    return {
        "pool_stats": get_pool_stats(),
        "environment": settings.ENVIRONMENT
    }


@app.get("/tools/metadata")
async def get_tools_metadata():
    """
    Get metadata for all available MCP tools.

    Reads meta.yaml files from each tool directory and returns
    them as JSON for the frontend to dynamically render tool cards.

    Returns:
        dict: Tool metadata with tool names as keys
    """
    tools_dir = Path(__file__).parent / "tools"
    tools_metadata = {}

    # Iterate through each subdirectory in tools/
    for tool_dir in tools_dir.iterdir():
        if tool_dir.is_dir() and not tool_dir.name.startswith('__'):
            meta_file = tool_dir / "meta.yaml"

            if meta_file.exists():
                try:
                    with open(meta_file, 'r') as f:
                        metadata = yaml.safe_load(f)
                        if metadata and 'name' in metadata:
                            tools_metadata[metadata['name']] = metadata
                except Exception as e:
                    details = {"tool": tool_dir.name, "error_type": type(e).__name__}
                    if settings.ENVIRONMENT == "development":
                        details["error"] = str(e)
                    log_system_event("metadata_load_error", details, level="error")

    return tools_metadata


@app.get("/")
async def root():
    """
    Serve the frontend HTML page.
    """
    html_path = Path(__file__).parent / "static" / "index.html"
    return FileResponse(html_path)


# ============================================================
# MCP Tool Endpoints
# ============================================================

# Register tool routers
# Each tool lives in its own folder under tools/
app.include_router(age_tool.router, prefix="/tools", tags=["Patient Age Filtering"])
app.include_router(full_info_tool.router, prefix="/tools", tags=["Patient Full Info"])

# VA-specific tools
app.include_router(search_exposure_tool.router, prefix="/tools", tags=["VA Eligibility"])
app.include_router(sc_disabilities_tool.router, prefix="/tools", tags=["VA Eligibility"])
app.include_router(overdue_veterans_tool.router, prefix="/tools", tags=["Quality of Care"])
app.include_router(presumptive_tool.router, prefix="/tools", tags=["VA Eligibility"])
app.include_router(sc_queue_tool.router, prefix="/tools", tags=["Workflow"])
app.include_router(sc_reminders_tool.router, prefix="/tools", tags=["Quality of Care"])
app.include_router(condition_exposure_tool.router, prefix="/tools", tags=["VA Eligibility"])
app.include_router(military_summary_tool.router, prefix="/tools", tags=["VA Eligibility"])


# ============================================================
# Error Handling
# ============================================================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Global exception handler for unhandled errors.

    Logs errors and returns consistent error responses.
    """
    details = {
        "path": str(request.url),
        "method": request.method,
        "error_type": type(exc).__name__,
    }
    if settings.ENVIRONMENT == "development":
        details["error"] = str(exc)
    log_system_event("unhandled_error", details, level="error")

    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": str(exc) if settings.ENVIRONMENT == "development" else "An error occurred"
        }
    )


# ============================================================
# Application Entry Point
# ============================================================

if __name__ == "__main__":
    # Run with uvicorn
    uvicorn.run(
        "main:app",
        host=settings.SERVER_HOST,
        port=settings.SERVER_PORT,
        reload=settings.ENVIRONMENT == "development",  # Auto-reload in dev mode
        log_level=settings.LOG_LEVEL.lower()
    )
