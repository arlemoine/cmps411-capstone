#!/usr/bin/env python3
"""
Production database schema initialization script.
Run this once to set up the user_data database and tables.

Usage:
    python3 init-prod-db.py

Environment variables:
    DB_HOST - RDS endpoint (default: from terraform output)
    DB_USER - Database username (default: dbadmin)
    DB_PASSWORD - Database password (required)
"""
import asyncpg
import asyncio
import os
import sys

async def main():
    db_host = os.getenv("DB_HOST", "healthcare-ai-prod-db.cg5ksmgumu7w.us-east-1.rds.amazonaws.com")
    db_user = os.getenv("DB_USER", "dbadmin")
    db_password = os.getenv("DB_PASSWORD")

    if not db_password:
        print("ERROR: DB_PASSWORD environment variable is required")
        sys.exit(1)

    db_url = f"postgresql://{db_user}:{db_password}@{db_host}:5432"

    print(f"Connecting to {db_host}...")

    # Step 1: Create user_data database
    conn = await asyncpg.connect(f"{db_url}/postgres")
    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = 'user_data'"
        )
        if not exists:
            print("Creating user_data database...")
            await conn.execute("CREATE DATABASE user_data")
            print("✓ Database created")
        else:
            print("✓ Database already exists")
    finally:
        await conn.close()

    # Step 2: Create schema
    conn = await asyncpg.connect(f"{db_url}/user_data")
    try:
        print("Creating schema...")

        await conn.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
        print("✓ UUID extension enabled")

        # Users table
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                email VARCHAR(255) UNIQUE,
                username VARCHAR(100),
                display_name VARCHAR(100),
                theme_preference VARCHAR(10) DEFAULT 'light' CHECK (theme_preference IN ('light', 'dark', 'auto')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_login_at TIMESTAMP
            )
        ''')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)')

        # User identities table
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
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_user_identities_user ON user_identities(user_id)')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_user_identities_provider_lookup ON user_identities(provider, provider_user_id)')

        # Conversations table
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
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_conversations_created ON conversations(created_at DESC)')

        # Messages table
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
                content TEXT NOT NULL,
                sources JSONB,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id)')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at)')

        # Bookmarks table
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
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_bookmarks_user ON bookmarks(user_id)')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_bookmarks_conversation ON bookmarks(conversation_id)')

        # Activity log table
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
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_activity_log_user ON user_activity_log(user_id)')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_activity_log_created ON user_activity_log(created_at DESC)')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_activity_log_type ON user_activity_log(activity_type)')

        print("✓ All tables created")

        # Verify
        tables = await conn.fetch('''
            SELECT tablename FROM pg_tables
            WHERE schemaname = 'public'
            ORDER BY tablename
        ''')
        print(f"\n✓ Schema initialization complete! Created {len(tables)} tables:")
        for table in tables:
            print(f"  - {table['tablename']}")

    finally:
        await conn.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)
