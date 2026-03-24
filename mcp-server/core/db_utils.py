"""
Database Connection Pooling

Creates a pool of reusable database connections for performance.

Key Concepts:
- **Connection Pool**: A cache of open database connections that can be reused
- **Async Engine**: SQLAlchemy's async database connector (uses asyncpg for PostgreSQL)
- **Session**: A single "conversation" with the database (begin, query, commit, close)
"""

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from sqlalchemy import text
from typing import AsyncGenerator

from core.config import settings
from core.structured_logger import logger

# Use the global StructuredLogger instance for consistent JSON logging

# ============================================================
# Global Variables
# ============================================================

# SQLAlchemy async engine - created once at startup
engine = None

# Session factory - creates new sessions from the pool
AsyncSessionLocal = None

# Base class for all ORM models (used in models.py)
Base = declarative_base()


# ============================================================
# Database Initialization
# ============================================================

async def init_db() -> None:
    """
    Initialize database connection pool.

    Called once when the FastAPI app starts (in main.py startup event).

    Creates:
    1. Async engine with connection pooling
    2. Session factory for creating database sessions

    Connection Pool Settings (from config.py):
    - pool_size=10: Keep 10 connections open
    - max_overflow=5: Allow 5 extra connections during spikes
    - pool_timeout=30: Wait 30s for available connection
    - pool_pre_ping=True: Test connections before using (prevents stale connections)
    - pool_recycle=3600: Recycle connections after 1 hour
    """
    global engine, AsyncSessionLocal

    logger.info("db_pool_initialization_start",
                details={"database_url_hidden": settings.DATABASE_URL.split("@")[1]})  # Hide password in logs

    try:
        # Create async engine with connection pooling
        engine = create_async_engine(
            settings.DATABASE_URL,

            # Connection pool configuration
            pool_size=settings.DB_POOL_SIZE,  # 10 persistent connections
            max_overflow=settings.DB_MAX_OVERFLOW,  # +5 temporary connections = 15 total max
            pool_timeout=settings.DB_POOL_TIMEOUT,  # Wait 30s for connection
            pool_pre_ping=True,  # Test connection health before using
            pool_recycle=settings.DB_POOL_RECYCLE,  # Recycle after 1 hour

            # Logging and debugging
            echo=settings.ENVIRONMENT == "development",  # Log SQL queries in dev mode
        )

        # Create session factory
        # This is a factory pattern - it creates new sessions on demand
        AsyncSessionLocal = async_sessionmaker(
            engine,
            class_=AsyncSession,
            expire_on_commit=False,  # Don't expire objects after commit (performance)
            autocommit=False,  # Explicit commit required (safety)
            autoflush=False,  # Explicit flush required (control)
        )

        logger.info("db_pool_initialized",
                   details={
                       "pool_size": settings.DB_POOL_SIZE,
                       "max_connections": settings.DB_POOL_SIZE + settings.DB_MAX_OVERFLOW
                   })

    except Exception as e:
        logger.error(
            "db_pool_initialization_failed",
            details={"error_type": type(e).__name__},
        )
        raise


async def close_db() -> None:
    """
    Gracefully close database connection pool.

    Called when the FastAPI app shuts down (in main.py shutdown event).

    Important for:
    1. Releasing database connections
    2. Preventing connection leaks
    3. Clean Docker container shutdown
    """
    global engine

    if engine:
        logger.info("db_pool_closing_start")
        await engine.dispose()
        logger.info("db_pool_closed")


# ============================================================
# Database Session Dependency
# ============================================================

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that provides database sessions.

    This is a context manager that:
    1. Gets a connection from the pool
    2. Creates a session
    3. Yields the session to the route handler
    4. Automatically closes the session when done (even if error occurs)

    Usage in routes:
        @router.get("/patients")
        async def get_patients(db: AsyncSession = Depends(get_db)):
            result = await db.execute(select(Patient))
            return result.scalars().all()

    Why use Depends() instead of creating sessions manually?
    - Automatic session cleanup (prevents connection leaks)
    - FastAPI handles the async context automatically
    - Easier to test (can inject mock database)

    Flow:
    1. Request comes in
    2. get_db() gets connection from pool
    3. Session is yielded to route handler
    4. Route handler does database work
    5. get_db() automatically closes session (connection returns to pool)
    """
    if not AsyncSessionLocal:
        raise RuntimeError(
            "Database not initialized. Call init_db() first (check main.py startup event)"
        )

    # Create new session from pool
    async with AsyncSessionLocal() as session:
        try:
            logger.debug("db_session_created")
            yield session  # Provide session to route handler
            logger.debug("db_session_closed")
        except Exception as e:
            # If error occurs, rollback any pending changes
            await session.rollback()
            logger.error(
                "db_session_error",
                details={"error_type": type(e).__name__},
            )
            raise
        finally:
            # Always close session (returns connection to pool)
            await session.close()


# ============================================================
# Health Check
# ============================================================

async def test_connection() -> bool:
    """
    Test database connectivity.

    Used for health check endpoints and startup validation.

    Returns:
        bool: True if database is reachable, False otherwise
    """
    if not engine:
        logger.error("db_connection_test_failed", details={"error": "engine not initialized"})
        return False

    try:
        # Simple query to test connection
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))

        logger.info("db_connection_test_successful")
        return True

    except Exception as e:
        logger.error(
            "db_connection_test_failed",
            details={"error_type": type(e).__name__},
        )
        return False


# ============================================================
# Statistics and Monitoring
# ============================================================

def get_pool_stats() -> dict:
    """
    Get current connection pool statistics.

    Useful for monitoring and debugging performance issues.

    Returns:
        dict: Pool statistics including:
            - size: Current number of connections
            - checked_in: Available connections
            - checked_out: Connections currently in use
            - overflow: Temporary connections beyond pool_size
    """
    if not engine:
        return {"error": "Engine not initialized"}

    pool = engine.pool
    return {
        "size": pool.size(),  # Total connections in pool
        "checked_in": pool.checked_in(),  # Available connections
        "checked_out": pool.checked_out(),  # Connections in use
        "overflow": pool.overflow(),  # Temporary connections
        "capacity": settings.DB_POOL_SIZE + settings.DB_MAX_OVERFLOW,  # Maximum possible
    }
