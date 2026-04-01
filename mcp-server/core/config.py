"""
Configuration Management

Loads settings from environment variables using Pydantic.
- Development: Reads from .env file
- Production: Reads from AWS Secrets Manager (via environment variables set by ECS)
"""

from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    Pydantic automatically:
    1. Reads from .env file if present
    2. Validates types (str, int, bool)
    3. Provides defaults where specified
    4. Raises errors for missing required fields
    """

    # ============================================================
    # Database Configuration
    # ============================================================
    DATABASE_URL: str  # Required - no default
    # Format: postgresql+asyncpg://user:password@host:port/database
    # Example: postgresql+asyncpg://dev:devpass@localhost:5432/patient_data

    DB_POOL_SIZE: int = 10
    # Number of database connections to keep open
    # Why 10? Balances performance vs resource usage
    # Too low = requests wait for available connection
    # Too high = database gets overwhelmed

    DB_MAX_OVERFLOW: int = 5
    # Additional connections allowed beyond pool_size during traffic spikes
    # Total max connections = pool_size + max_overflow = 15

    DB_POOL_TIMEOUT: int = 30
    # Seconds to wait for an available connection before erroring
    # Healthcare context: 30s gives time during busy clinic hours

    DB_POOL_RECYCLE: int = 3600
    # Recycle connections after 1 hour (3600 seconds)
    # Why? Prevents stale connections from network issues

    # ============================================================
    # JWT Authentication Configuration
    # ============================================================
    JWT_SECRET_KEY: str = "dev-secret-key-change-in-production"
    # Used to sign and verify JWT tokens
    # MUST be changed in production and stored in AWS Secrets Manager

    JWT_ALGORITHM: str = "HS256"
    # HMAC with SHA-256 - standard, secure, fast

    JWT_EXPIRATION_MINUTES: int = 60
    # Tokens expire after 1 hour
    # Short expiration = better security (stolen tokens expire quickly)
    # Healthcare: 60 min balances security vs user experience

    # ============================================================
    # AWS Configuration
    # ============================================================
    AWS_REGION: str = "us-east-1"
    # Where our AWS resources live (Secrets Manager, RDS)

    ENVIRONMENT: str = "development"
    # Values: "development", "staging", "production"
    # Controls logging level, AWS usage, etc.

    # ============================================================
    # Server Configuration
    # ============================================================
    SERVER_HOST: str = "0.0.0.0"
    # Bind to all network interfaces (allows Docker access)

    SERVER_PORT: int = 8000
    # Standard FastAPI port

    LOG_LEVEL: str = "INFO"
    # Options: DEBUG, INFO, WARNING, ERROR, CRITICAL
    # Development: DEBUG, Production: INFO or WARNING

    # ============================================================
    # HIPAA Audit Configuration
    # ============================================================
    AUDIT_LOG_PATH: Optional[str] = "/var/log/mcp-server/audit.log"
    # Local file in development, CloudWatch in production

    # ============================================================
    # Pydantic Configuration
    # ============================================================
    class Config:
        """Pydantic configuration"""
        env_file = ".env"  # Load from .env file if present
        env_file_encoding = "utf-8"
        case_sensitive = True  # DATABASE_URL != database_url


# Global settings instance
# This gets imported everywhere: from core.config import settings
settings = Settings()


def get_settings() -> Settings:
    """
    FastAPI dependency for injecting settings.

    Usage in routes:
        @router.get("/health")
        def health_check(config: Settings = Depends(get_settings)):
            return {"environment": config.ENVIRONMENT}

    Why use a function instead of importing settings directly?
    - Easier to mock in tests
    - FastAPI best practice for dependencies
    """
    return settings
