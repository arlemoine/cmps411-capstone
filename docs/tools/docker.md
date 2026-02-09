# Docker Reference

Quick reference for Docker commands and workflows used in this project.

## Why Docker

Docker provides consistent development environments across the team. Everyone runs the same container images with the same dependencies, eliminating "works on my machine" problems.

**Benefits:**
- Consistent environment across team members
- Easy onboarding (no manual dependency installation)
- Production parity (dev environment matches deployment)
- Isolated services (each component runs in its own container)

## Common Commands

### Starting Services

```bash
cd infra/docker
docker compose up -d
```

**Flags:**
- `-d` - Detached mode (run in background)
- `--build` - Rebuild images before starting

**Start specific service:**
```bash
docker compose up mcp-server -d
```

### Stopping Services

```bash
# Stop all services
docker compose down

# Stop specific service
docker compose stop mcp-server
```

### Viewing Status

```bash
# List running containers
docker compose ps

# Or
docker container ps

# View all containers (including stopped)
docker container ps -a
```

### Viewing Logs

```bash
# All services
docker compose logs

# Specific service
docker compose logs mcp-server

# Follow logs (live updates)
docker compose logs -f mcp-server

# Last 100 lines
docker compose logs --tail=100 mcp-server
```

### Restarting Services

```bash
# Restart all services
docker compose restart

# Restart specific service
docker compose restart mcp-server
```

### Entering Containers

```bash
# Open bash shell in running container
docker container exec -it capstone-mcp-server bash

# Exit the container
exit
```

**Use this to:**
- Test dependencies before requesting installation
- Debug issues inside container
- Inspect running environment

### Rebuilding Containers

```bash
# Rebuild and restart all services
docker compose up --build -d

# Rebuild specific service
docker compose build mcp-server
docker compose up mcp-server -d
```

**When to rebuild:**
- After Dockerfile changes
- After requirements.txt or package.json changes
- Usually handled by Infra lead

## Dependency Management

**Testing dependencies:**
```bash
# 1. Enter container
docker container exec -it capstone-mcp-server bash

# 2. Test install
pip install new_library_name

# 3. Test your code with the new library

# 4. Exit (changes are temporary!)
exit
```

**Adding dependencies permanently:**
1. Test inside container (above)
2. Log request in Jira (Epic 2 - Infrastructure)
3. Infra lead updates requirements.txt/package.json
4. Infra lead rebuilds container
5. Team pulls updated image

**Never commit changes made inside containers** - they're temporary.

## Volume Mounts

Your local code is mounted into containers for hot-reload:

```yaml
volumes:
  - ../../mcp-server:/app
```

**This means:**
- Edit files on your machine
- Changes reflect immediately in container
- No rebuild needed for code changes
- Dependency changes still require rebuild

## Networking

Services communicate via Docker bridge network:

```python
# From llm-orchestrator, call mcp-server:
MCP_SERVER_URL = "http://mcp-server:8000"
# Not http://localhost:8000
```

**Service names:**
- `mcp-server` - MCP Server (port 8000)
- `llm-orchestrator` - LLM Orchestrator (port 8080)
- `chat-ui` - Chat UI (port 3000)

## Troubleshooting

**Services won't start:**
```bash
# Check port conflicts
lsof -i :8000
lsof -i :8080
lsof -i :3000

# Try clean restart
docker compose down
docker compose up -d
```

**Code changes not reflecting:**
```bash
# Verify volume mount in docker-compose.yml
docker compose config

# Restart service
docker compose restart <service>
```

**Database connection fails:**
- Check .env file configuration
- Verify AWS credentials
- Check logs: `docker compose logs mcp-server`

**Container crashes immediately:**
```bash
# View logs for errors
docker compose logs <service>

# Try running without detached mode to see errors
docker compose up <service>
```

**Out of disk space:**
```bash
# Clean up unused images/containers
docker system prune -a

# Warning: removes all stopped containers and unused images
```

## VS Code Dev Containers (Optional)

For GUI-based workflow:

1. Install Docker Desktop
2. Install VS Code "Dev Containers" extension
3. Open project in VS Code
4. Click "Reopen in Container" when prompted

**Benefits:**
- No manual docker compose commands
- Editor attached to container
- IntelliSense works with container dependencies

## Quick Reference

| Task | Command |
|------|---------|
| Start all services | `docker compose up -d` |
| Stop all services | `docker compose down` |
| View running containers | `docker compose ps` |
| View logs | `docker compose logs -f <service>` |
| Restart service | `docker compose restart <service>` |
| Enter container | `docker exec -it <container> bash` |
| Rebuild container | `docker compose build <service>` |

## Important Notes

- All Docker changes coordinated with Infra lead
- Don't modify docker-compose.yml without approval
- Don't commit .env files
- Don't commit from inside containers
- Volume mounts enable hot-reload
- Use service names (not localhost) for inter-service communication
