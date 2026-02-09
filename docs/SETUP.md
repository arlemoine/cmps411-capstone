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

## Architecture Overview

The system has four main components:

```
User → Chat UI → LLM Orchestrator → RAG (Bedrock KB)
                        ↓
                   MCP Server → AWS RDS Database
```

- **Chat UI**: React frontend for user queries
- **LLM Orchestrator**: Routes queries to RAG or MCP, calls AWS Bedrock
- **MCP Server**: Safe database query tools
- **RAG Pipeline**: Document ingestion to AWS Bedrock Knowledge Base

All components run in Docker containers locally and deploy to AWS ECS in production.

## Environment Variables

Create `.env` files in each component directory (do not commit these):

### MCP Server (.env)
```bash
# AWS Database (provided by Infra lead)
AWS_REGION=us-east-1
DATABASE_SECRET_NAME=healthcare/rds/credentials

# Local development (optional)
DATABASE_URL=postgresql://user:pass@host:5432/dbname
```

### LLM Orchestrator (.env)
```bash
AWS_REGION=us-east-1
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20240620-v1:0
BEDROCK_KB_ID=<your-kb-id>
MCP_SERVER_URL=http://mcp-server:8000
```

### Chat UI (.env)
```bash
VITE_API_URL=http://localhost:8080
```

## Development Workflow

1. **Code changes are live**: Your local code is mounted into containers - no rebuild needed
2. **View logs**: `docker compose logs -f <service-name>`
3. **Stop services**: `docker compose down`
4. **Restart specific service**: `docker compose restart <service-name>`

## Component-Specific Setup

For detailed setup instructions for your component, see:
- [Chat UI](components/chat_ui.md)
- [LLM Orchestrator](components/llm_orchestrator.md)
- [MCP Server](components/mcp_server.md)
- [RAG Pipeline](components/rag_pipeline.md)
- [Infrastructure](components/infra.md)

## Common Issues

**Services won't start**
- Check if ports are already in use: `lsof -i :8000`
- Try `docker compose down` then `docker compose up -d`

**Database connection fails**
- Verify AWS credentials are configured
- Check DATABASE_SECRET_NAME matches AWS Secrets Manager
- Contact Infra lead for credentials

**Code changes not reflecting**
- Verify volume mounts in docker-compose.yml
- Some changes require restart: `docker compose restart <service>`

## Next Steps

1. Read your component's documentation in `docs/components/`
2. Check `docs/tools/docker.md` for Docker command reference
3. Review `docs/extra/tech_stack_concepts.md` for architecture concepts
