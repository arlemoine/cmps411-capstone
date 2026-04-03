-- Healthcare AI Capstone - User Application Database
-- Separate database for application user data (not clinical patient data)
-- Database: user_data
--
-- ARCHITECTURE NOTE:
-- This uses a two-table identity mapping pattern to decouple application user IDs
-- from authentication provider IDs (Cognito 'sub'). This allows:
-- - Switching auth providers without losing user data
-- - Multiple auth methods per user (email + social login)
-- - Cognito user pool recreation without data loss
-- - Account linking/merging
--
-- See docs/concepts/authentication.md for full architecture details

-- Connect to the user_data database (created by 00-create-databases.sql)
\c user_data

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================================
-- CORE USER TABLES
-- ============================================================================

-- Users table - YOUR internal source of truth
-- This ID is stable and never changes, regardless of auth provider changes
-- email is nullable: Cognito access tokens carry no email claim by default.
-- Cognito-authenticated users are provisioned via user_identities (sub lookup).
-- Email can be populated separately via a profile update when available.
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE,
    username VARCHAR(100),
    display_name VARCHAR(100),
    theme_preference VARCHAR(10) DEFAULT 'light' CHECK (theme_preference IN ('light', 'dark', 'auto')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login_at TIMESTAMP
);

CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_users_username ON users(username);

-- User identities - Maps auth providers to internal user IDs
-- Allows multiple auth methods per user and provider switching
CREATE TABLE IF NOT EXISTS user_identities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider VARCHAR(50) NOT NULL,  -- 'cognito', 'google', 'github', etc.
    provider_user_id VARCHAR(255) NOT NULL,  -- The 'sub' from Cognito or external ID
    provider_metadata JSONB,  -- Store extra provider data (profile info, etc.)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(provider, provider_user_id)
);

CREATE INDEX idx_user_identities_user ON user_identities(user_id);
CREATE INDEX idx_user_identities_provider_lookup ON user_identities(provider, provider_user_id);

-- ============================================================================
-- CHAT/CONVERSATION TABLES
-- ============================================================================

-- Chat conversations
CREATE TABLE IF NOT EXISTS conversations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_conversations_user ON conversations(user_id);
CREATE INDEX idx_conversations_created ON conversations(created_at DESC);

-- Chat messages within conversations
CREATE TABLE IF NOT EXISTS messages (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    sources JSONB,  -- Store RAG sources as JSON array
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_messages_conversation ON messages(conversation_id);
CREATE INDEX idx_messages_created ON messages(created_at);

-- ============================================================================
-- USER PREFERENCES/BOOKMARKS
-- ============================================================================

-- Bookmarks/favorites
CREATE TABLE IF NOT EXISTS bookmarks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    conversation_id UUID REFERENCES conversations(id) ON DELETE CASCADE,
    title VARCHAR(255),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_bookmarks_user ON bookmarks(user_id);
CREATE INDEX idx_bookmarks_conversation ON bookmarks(conversation_id);

-- ============================================================================
-- AUDIT/ACTIVITY TRACKING
-- ============================================================================

-- User activity log (optional - for security/debugging)
CREATE TABLE IF NOT EXISTS user_activity_log (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    activity_type VARCHAR(50) NOT NULL,  -- 'login', 'logout', 'password_change', etc.
    ip_address INET,
    user_agent TEXT,
    metadata JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_activity_log_user ON user_activity_log(user_id);
CREATE INDEX idx_activity_log_created ON user_activity_log(created_at DESC);
CREATE INDEX idx_activity_log_type ON user_activity_log(activity_type);
