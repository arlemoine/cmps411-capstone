# Infrastructure

## General

Infrastructure manages Docker, AWS resources, and CI/CD pipelines. This component provides the foundation for local development and production deployment.

**Key responsibilities:**
- Docker environment for local development
- AWS infrastructure (ECS, RDS, S3, IAM)
- CI/CD pipelines (GitHub Actions)
- Environment configuration
- Dependency management
- Deployment automation

**Tech stack:** Docker, Terraform, GitHub Actions, AWS (ECS/Fargate, RDS, S3, Bedrock)

**Managed by:** Infra lead (Adriean)

## Setup

Team members should follow setup.md. This document is for Infra lead reference.

### Local Development Environment

1. **Docker Compose** (`infra/docker/docker-compose.yml`)
   - Defines all services (mcp-server, llm-orchestrator, chat-ui)
   - Configures volumes for hot-reload
   - Sets up networking between services

2. **Starting services**
   ```bash
   cd infra/docker
   docker compose up -d
   ```

3. **Stopping services**
   ```bash
   docker compose down
   ```

## Development

### Project Structure
```
infra/
├── docker/
│   └── docker-compose.yml      # Local dev environment
├── terraform/                  # Infrastructure as Code (planned)
│   ├── main.tf
│   ├── variables.tf
│   └── outputs.tf
└── github/
    └── workflows/              # CI/CD pipelines (planned)
        ├── deploy-mcp.yml
        ├── deploy-orchestrator.yml
        └── deploy-ui.yml
```

### Services Configuration

**Current services:**
| Service | Port | Description |
|---------|------|-------------|
| mcp-server | 8000 | MCP server with database query tools |
| llm-orchestrator | 8080 | Query routing and Bedrock integration |
| chat-ui | 3000 | Frontend React application |

### Environment Variables

Managed via `.env` files (not committed):

**Template (.env.example):**
```bash
# AWS
AWS_REGION=us-east-1
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20240620-v1:0
BEDROCK_KB_ID=XXXXXXXXXX

# MCP Server
DATABASE_SECRET_NAME=healthcare/rds/credentials

# LLM Orchestrator
MCP_SERVER_URL=http://mcp-server:8000

# Chat UI
VITE_API_URL=http://localhost:8080
```

### Dependency Management

**Process:**
1. Team member identifies need for new dependency
2. Team member logs request in Jira (Epic 2)
3. Infra lead updates requirements.txt or package.json
4. Infra lead rebuilds container
5. Team pulls updated image

**Testing dependencies before requesting:**
```bash
# Enter running container
docker container exec -it capstone-mcp-server bash

# Test dependency
pip install new_library

# Exit and log request (changes are temporary)
exit
```

### AWS Infrastructure (Planned)

**Resources to provision:**
- **ECS Cluster:** Run containerized services
- **Fargate:** Serverless container compute
- **RDS (PostgreSQL):** Patient database
- **ECR:** Container image registry
- **S3:** Document storage for RAG
- **Bedrock:** AI models and Knowledge Base
- **Lambda:** Document ingestion triggers
- **VPC:** Network isolation
- **IAM:** Permissions and roles
- **Secrets Manager:** Database credentials

### CI/CD Pipeline (Planned)

**Workflow:**
1. Push code to `main` branch
2. GitHub Actions triggers build
3. Build Docker image
4. Push to AWS ECR
5. Update ECS service
6. Run smoke tests
7. Notify team

**Per-component pipelines:**
- `deploy-mcp.yml` - MCP server deployment
- `deploy-orchestrator.yml` - LLM orchestrator deployment
- `deploy-ui.yml` - Chat UI deployment

## Q&A

**Q: How do I request a new dependency?**
A: Log in Jira (Epic 2) with component name and dependency details. Infra lead will update and rebuild.

**Q: Can I modify docker-compose.yml?**
A: No. Coordinate with Infra lead for any changes.

**Q: Services won't start - what do I check?**
A:
- Port conflicts: `lsof -i :8000`
- Docker Desktop running?
- Try: `docker compose down && docker compose up -d`
- Check logs: `docker compose logs <service>`

**Q: How do I view logs for a service?**
A: `docker compose logs -f <service-name>`

**Q: Do I need AWS credentials locally?**
A: Yes, for services that call AWS APIs (MCP server, LLM orchestrator). Infra lead provides access.

**Q: What if I need a new environment variable?**
A: Log request in Jira. Infra lead will add to docker-compose.yml and document in setup.md.

**Q: How does deployment work?**
A: Push to `main` → CI/CD builds → Deploys to ECS. Fully automated (once set up).

**Q: Where are production logs?**
A: AWS CloudWatch. Infra lead provides access.
