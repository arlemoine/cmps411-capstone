# Project Setup

Complete guide to setting up the healthcare AI system on your local machine.

## Prerequisites

- Git
- Docker Desktop (Windows/Mac) or Docker Engine (Linux)
- AWS account access (provided by Infra lead)
- Code editor (VS Code recommended)

## Quick Start

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd CMPS411
   ```

2. **Start services**
   ```bash
   cd infra/docker
   docker compose up -d
   ```

3. **Verify services are running**
   ```bash
   docker container ps
   ```

4. **Access services**
   - Chat UI: http://localhost:3000
   - MCP Server: http://localhost:8000
   - LLM Orchestrator: http://localhost:8080

## Verifying Services

After starting services, verify everything is healthy:

**1. Check all containers are running:**
```bash
docker compose ps
# All services should show "Up"
```

**2. Check service health endpoints:**
```bash
# MCP Server
curl http://localhost:8000/health

# LLM Orchestrator
curl http://localhost:8080/health

# Chat UI (open in browser or curl)
curl http://localhost:3000
```

**3. Check logs for errors:**
```bash
# View all logs
docker compose logs

# View specific service logs
docker compose logs mcp-server
docker compose logs llm-orchestrator
docker compose logs chat-ui
```

### Database Setup and Verification

This section provides instructions for resetting and verifying the local PostgreSQL database.

#### Resetting the Database

To wipe all data and reinitialize, useful after schema changes or to start with fresh data:

```bash
cd infra/docker
docker compose down -v  # Remove volumes
docker compose up       # Recreate with fresh data
```

#### Verifying Database Setup

Connect to the database and check if the expected seed data has loaded. From the `infra/docker` directory:

```bash
docker exec capstone-database psql -U dev -d healthcare -c "SELECT COUNT(*) FROM patients;"
# Should return: 999

docker exec capstone-database psql -U dev -d healthcare -c "SELECT COUNT(*) FROM military_service;"
# Should return: 999
```

**Everything works checklist:**
- [ ] All containers show "Up" status
- [ ] Health endpoints return successful responses
- [ ] No error messages in logs
- [ ] Chat UI loads in browser
- [ ] Database connection successful

## Architecture Overview

The system has four main components:

```
User → Chat UI → LLM Orchestrator → RAG (Bedrock KB)
                        ↓
                   MCP Server → Database (PostgreSQL)
```

For a detailed understanding of the system's architecture, refer to the [Infrastructure Overview](infrastructure.md) and [Tech Stack Concepts](../extra/tech_stack_concepts.md) documents.

## Environment Variables

Environment variables are managed using `.env` files. **These files should never be committed to version control.**

1.  **Copy the example file**: Navigate to `infra/docker/` and copy `.env.example` to `.env`:
    ```bash
    cd infra/docker/
    cp .env.example .env
    ```
2.  **Update `.env`**: Edit the newly created `.env` file with your specific configurations.
    *   For `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`, use credentials provided by the Infra lead.
    *   For component-specific variables (e.g., `API_KEY` for Orchestrator, `DATABASE_URL` for MCP Server, `VITE_API_URL` for Chat UI), refer to each component's `README.md` for details and examples.

## Development Workflow

1. **Code changes are live**: Your local code is mounted into containers - no rebuild needed
2. **View logs**: `docker compose logs -f <service-name>`
3. **Stop services**: `docker compose down`
4. **Restart specific service**: `docker compose restart <service-name>`

## Component-Specific Details

For detailed information on each component's setup, environment variables, and development specifics, refer to their respective README files:
- [Chat UI README](../../chat-ui/README.md)
- [LLM Orchestrator README](../../llm-orchestrator/README.md)
- [MCP Server README](../../mcp-server/README.md)

## Common Issues

**Services won't start**
- Check if ports are already in use: `lsof -i :8000`
- Try `docker compose down` then `docker compose up -d`

**Database connection fails**
- Verify AWS credentials are configured
- Check `DATABASE_SECRET_NAME` matches AWS Secrets Manager
- Contact Infra lead for credentials

**Code changes not reflecting**
- Verify volume mounts in `docker-compose.yml`
- Some changes require restart: `docker compose restart <service>`

## Next Steps

1.  Explore the [main `README.md`](../../README.md) for a project overview.
2.  Review specific component details in their respective `README.md` files (see above).
3.  Check the [Docker Reference](../tools/docker.md) for detailed Docker commands and workflow.
4.  Review [Architecture Concepts](../extra/tech_stack_concepts.md) for a deeper understanding of the project's technical foundation.

