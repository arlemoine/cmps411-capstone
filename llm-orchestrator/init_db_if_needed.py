#!/usr/bin/env python3
"""One-time database initialization - runs on first orchestrator startup."""
import asyncpg
import asyncio
import os
import logging

logger = logging.getLogger("orchestrator.db_init")

async def init_db_if_needed():
    """Initialize user_data database if it doesn't exist."""
    user_db_url = os.getenv("USER_DB_URL", "")
    if not user_db_url:
        logger.warning("USER_DB_URL not set, skipping DB initialization")
        return

    try:
        # Try to connect to user_data
        conn = await asyncpg.connect(user_db_url)
        # Check if user_identities table exists
        exists = await conn.fetchval(
            "SELECT EXISTS (SELECT FROM pg_tables WHERE tablename = 'user_identities')"
        )
        await conn.close()

        if exists:
            logger.info("Database schema already initialized")
            return

        logger.info("Initializing database schema...")

        # Schema doesn't exist, create it
        await _create_schema(user_db_url)
        logger.info("✓ Database schema initialized successfully")

    except asyncpg.InvalidCatalogNameError:
        # Database doesn't exist, need to create it
        logger.info("user_data database doesn't exist, creating...")
        await _create_database_and_schema(user_db_url)

    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        # Don't crash the app, just log the error
        # Admin will need to manually run init script


async def _create_database_and_schema(user_db_url: str):
    """Create database and schema (requires superuser)."""
    # Parse URL to get postgres connection
    # postgresql://user:pass@host:port/user_data
    parts = user_db_url.split("/")
    postgres_url = "/".join(parts[:-1]) + "/postgres"

    conn = await asyncpg.connect(postgres_url)
    try:
        await conn.execute("CREATE DATABASE user_data")
        logger.info("✓ Created user_data database")
    finally:
        await conn.close()

    await _create_schema(user_db_url)


async def _create_schema(user_db_url: str):
    """Create all tables and indexes."""
    conn = await asyncpg.connect(user_db_url)
    try:
        await conn.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')

        # Users table
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                email VARCHAR(255) UNIQUE,
                username VARCHAR(100),
                display_name VARCHAR(100),
                theme_preference VARCHAR(10) DEFAULT 'light',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_login_at TIMESTAMP
            )
        ''')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)')

        # User identities
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS user_identities (
                id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                provider VARCHAR(50) NOT NULL,
                provider_user_id VARCHAR(255) NOT NULL,
                provider_metadata JSONB,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(provider, provider_user_id)
            )
        ''')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_user_identities_provider_lookup ON user_identities(provider, provider_user_id)')

        # Conversations
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS conversations (
                id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title VARCHAR(255),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations(user_id)')

        # Messages
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role VARCHAR(20) NOT NULL,
                content TEXT NOT NULL,
                sources JSONB,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id)')

        # Bookmarks
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS bookmarks (
                id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                conversation_id UUID REFERENCES conversations(id) ON DELETE CASCADE,
                title VARCHAR(255),
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Activity log
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS user_activity_log (
                id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                activity_type VARCHAR(50) NOT NULL,
                ip_address INET,
                user_agent TEXT,
                metadata JSONB,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        logger.info("✓ Created all tables and indexes")
    finally:
        await conn.close()
