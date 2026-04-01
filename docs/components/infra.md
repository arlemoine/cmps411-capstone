# Infrastructure

## General

Infrastructure manages Docker, AWS resources, and CI/CD pipelines. This component provides the foundation for local development and production deployment.

**Key responsibilities:**
- Docker environment for local development
- AWS infrastructure (ECS, RDS, S3, IAM)
- CI/CD pipelines
- Environment configuration
- Dependency management
- Deployment automation

**Tech stack:** Docker, Terraform, CI/CD automation, AWS (ECS/Fargate, RDS, S3, Bedrock)

**Managed by:** Infra lead

## Setup

Team members should follow [setup.md](../setup.md) for general project setup and Docker commands. This document is for Infra lead reference.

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
└── ci_cd/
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
| postgres | 5432 | PostgreSQL database (clinical + user data) |

### Database Architecture

**Two databases run in the same PostgreSQL instance:**

**patient_data** (Clinical Data)
- Patient records, diagnoses, medications, lab results, etc.
- Accessed via MCP server tools
- Schema: `infra/docker/init/01-schema-patients.sql`
- Seed data: `infra/docker/init/02-seed-patients.sql`

**user_data** (Application User Data)
- User accounts, preferences, chat history, bookmarks
- Uses identity mapping pattern for Cognito integration
- Schema: `infra/docker/init/03-schema-users.sql`
- Architecture: See [Authentication Architecture](../concepts/authentication.md)

**Key architectural decision:** The `user_data` database uses a two-table identity mapping pattern (`users` + `user_identities`) that decouples internal user IDs from Cognito's `sub` attribute. This allows Cognito pool resets, provider switching, and account merging without losing user data. Email is the stable identifier across systems.

### Environment Variables

Environment variables are defined in `.env` files (not committed) and managed via ECS task definitions in production.

-   **Templates**: See `infra/docker/.env.example` for a comprehensive list of variables.
-   **Component-Specific Variables**: For details on variables specific to each service, refer to their respective `README.md` files:
    *   [Chat UI README](../../chat-ui/README.md)
    *   [LLM Orchestrator README](../../llm-orchestrator/README.md)
    *   [MCP Server README](../../mcp-server/README.md)

### Dependency Management

**Process for requesting new dependencies:**
1.  A team member identifies the need for a new dependency.
2.  The request is logged in Jira (Epic 2).
3.  The Infra lead updates the relevant `requirements.txt` or `package.json` file.
4.  The Infra lead rebuilds the affected container image.
5.  Team members pull the updated image.

For instructions on how to **test dependencies locally** before requesting, refer to the [Docker Reference](../tools/docker.md).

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

### Cognito User Management

**Setting user passwords via AWS CLI:**

After creating users in Terraform, you must set their passwords manually (Terraform cannot set passwords for security reasons).

**Set a permanent password:**
```bash
aws cognito-idp admin-set-user-password \
  --user-pool-id <USER_POOL_ID> \
  --username <USERNAME> \
  --password "<SecurePassword123!>" \
  --permanent
```

**Force password change on next login:**
```bash
aws cognito-idp admin-set-user-password \
  --user-pool-id <USER_POOL_ID> \
  --username <USERNAME> \
  --password "<TemporaryPassword123!>"
```

**Get current user pool ID:**
```bash
cd infra/terraform
terraform output cognito_user_pool_id
```

**List all users in the pool:**
```bash
aws cognito-idp list-users \
  --user-pool-id <USER_POOL_ID>
```

**Delete a user:**
```bash
aws cognito-idp admin-delete-user \
  --user-pool-id <USER_POOL_ID> \
  --username <USERNAME>
```

### CI/CD Pipeline (Planned)

**Workflow:**
1. Push code to `main` branch
2. The repository management system's automation triggers build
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

**Q: How do I set up Cognito user passwords?**
A: See the "Cognito User Management" section above. Passwords must be set via AWS CLI after Terraform creates the users.

**Q: How does user authentication work with Cognito?**
A: See [Authentication Architecture](../concepts/authentication.md) for the full design. Key points:
- Your database is the source of truth, not Cognito
- Cognito `sub` is mapped to internal user IDs via `user_identities` table
- Email is the stable identifier across systems
- Architecture supports Cognito resets and provider switching
