# Docker Setup Guide

## First Time Setup

1. Copy the environment template:

```bash
cd infra/docker
cp .env.example .env
```

2. Edit `.env` if needed (defaults work for local development)

3. Start the services:

```bash
docker compose up
```

The database will automatically initialize with schema, 999 patient records, and VA-specific veteran data on first startup (~60 seconds).

## Resetting the Database

To wipe all data and reinitialize:

```bash
docker compose down -v  # Remove volumes
docker compose up       # Recreate with fresh data
```

## Verifying Database Setup

Connect to the database and check:

```bash
docker exec capstone-database psql -U dev -d healthcare -c "SELECT COUNT(*) FROM patients;"
```

Should return: 999

Verify VA data loaded:

```bash
docker exec capstone-database psql -U dev -d healthcare -c "SELECT COUNT(*) FROM military_service;"
```

Should return: 999

## Architecture

Local development uses Docker Compose:

- **database**: PostgreSQL 15 with auto-initialized schema and seed data
- **mcp-server**: Python FastAPI service for database access
- **llm-orchestrator**: Python FastAPI service for query routing
- **chat-ui**: React TypeScript frontend

All services communicate via the `capstone` Docker network.

## Ports

- 3000: Chat UI
- 8080: LLM Orchestrator
- 8000: MCP Server
- 5432: PostgreSQL

## Production Deployment

Production deployment uses Terraform to provision AWS resources. See the `PROD_*` variables in `.env.example` for reference (managed by Terraform, not manually configured).
