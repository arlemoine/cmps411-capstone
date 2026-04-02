# Database Connection Validation Checklist

This document validates that all database connections are correctly configured after the dual-database refactor (patient_data + user_data).

## Local Docker Environment

### Docker Compose Configuration

**File:** `infra/docker/docker-compose.yml`

✅ **Database Container:**
```yaml
POSTGRES_DB: postgres  # Creates default database
```
- Init scripts create patient_data and user_data automatically

✅ **MCP Server:**
```yaml
DATABASE_URL=postgresql+asyncpg://dev:devpass@database:5432/patient_data
```
- Connects to patient_data ✓
- Accesses clinical patient records ✓

✅ **Orchestrator:**
```yaml
USER_DB_URL=postgresql://dev:devpass@database:5432/user_data
```
- Connects to user_data ✓
- Will access user authentication and chat history ✓

### Environment File

**File:** `infra/docker/.env`

✅ **Database Variables:**
```bash
POSTGRES_DB=postgres
DATABASE_URL=postgresql+asyncpg://dev:devpass@database:5432/patient_data
USER_DB_URL=postgresql://dev:devpass@database:5432/user_data
```

✅ **Cognito Variables:**
```bash
COGNITO_REGION=us-east-1
COGNITO_USER_POOL_ID=us-east-1_XBinEf5oU
COGNITO_CLIENT_ID=7g0gh4hagq65jmsd4pc3ka7bu6
```

### Database Initialization Scripts

**File:** `infra/docker/init/00-create-databases.sql`
```sql
CREATE DATABASE patient_data;  ✓
CREATE DATABASE user_data;     ✓
```

**File:** `infra/docker/init/01-schema-patients.sql`
```sql
\c patient_data  ✓
-- Creates 15 clinical tables
```

**File:** `infra/docker/init/02-seed-patients.sql`
```sql
\c patient_data  ✓
-- Inserts 999 patients
```

**File:** `infra/docker/init/03-schema-users.sql`
```sql
\c user_data  ✓
-- Creates 6 user/auth tables
```

## AWS/Terraform (Cloud Environment)

### Terraform Variables

**File:** `infra/terraform/variables.tf`

✅ **Database Name:**
```hcl
variable "db_name" {
  default = "postgres"  # RDS default, apps create patient_data/user_data
}
```

### RDS Instance

**File:** `infra/terraform/main.tf` (line ~240)

✅ **RDS Configuration:**
```hcl
resource "aws_db_instance" "main" {
  db_name = var.db_name  # Creates "postgres" database
}
```
- Manual step creates patient_data and user_data ✓

### ECS Task Definitions

**File:** `infra/terraform/main.tf`

✅ **MCP Server Task (line ~460):**
```hcl
environment = [
  {
    name  = "DATABASE_URL"
    value = "postgresql://dbadmin:PASSWORD@RDS_ENDPOINT/patient_data"
  }
]
```
- Connects to patient_data on RDS ✓

✅ **Orchestrator Task (line ~505):**
```hcl
environment = [
  {
    name  = "USER_DB_URL"
    value = "postgresql://dbadmin:PASSWORD@RDS_ENDPOINT/user_data"
  },
  {
    name  = "COGNITO_REGION"
    value = "us-east-1"
  },
  {
    name  = "COGNITO_USER_POOL_ID"
    value = aws_cognito_user_pool.dev_user_pool.id
  },
  {
    name  = "COGNITO_CLIENT_ID"
    value = aws_cognito_user_pool_client.dev_chat_ui_client.id
  }
]
```
- Connects to user_data on RDS ✓
- Has Cognito configuration ✓

## Application Code

### MCP Server

**File:** `mcp-server/core/config.py` (line 28)

✅ **Database Configuration:**
```python
DATABASE_URL: str  # From environment
# Example: postgresql+asyncpg://dev:devpass@localhost:5432/patient_data
```
- No hardcoded database names ✓
- Uses environment variable ✓

### Orchestrator

**Status:** Not yet implemented (future work)

Will need:
- `USER_DB_URL` connection to user_data
- Cognito JWT verification
- User identity mapping queries

## Validation Tests

### Local Docker Test

```bash
cd infra/docker

# Reset everything
docker compose down -v

# Start fresh
docker compose up -d

# Wait for initialization
sleep 10

# Verify patient_data
docker exec capstone-database psql -U dev -d patient_data -c "\dt"
# Should show: patients, diagnoses, medications, etc. (15 tables)

docker exec capstone-database psql -U dev -d patient_data -c "SELECT COUNT(*) FROM patients;"
# Should show: 999

# Verify user_data
docker exec capstone-database psql -U dev -d user_data -c "\dt"
# Should show: users, user_identities, conversations, messages, bookmarks, user_activity_log

# Test MCP server connection
curl http://localhost:8000/health
# Should return: {"status": "healthy"}
```

### Terraform Validation

```bash
cd infra/terraform

# Validate configuration
terraform validate
# Should pass ✓

# Plan (dry-run)
terraform plan
# Review outputs for DATABASE_URL and USER_DB_URL
```

## Common Issues & Solutions

### Issue: MCP server can't connect to database

**Symptoms:**
```
psycopg2.OperationalError: could not connect to server
```

**Check:**
1. Is database name correct in DATABASE_URL?
   ```bash
   echo $DATABASE_URL  # Should end with /patient_data
   ```
2. Does patient_data database exist?
   ```bash
   docker exec capstone-database psql -U dev -c "\l"
   ```

**Solution:** Restart containers to re-run init scripts
```bash
docker compose down -v && docker compose up -d
```

### Issue: Tables don't exist

**Symptoms:**
```
relation "patients" does not exist
```

**Check:**
1. Are you connected to the right database?
   ```bash
   # Wrong
   psql -d postgres
   
   # Right
   psql -d patient_data
   ```

**Solution:** Verify init scripts ran
```bash
docker compose logs database | grep "CREATE TABLE"
```

### Issue: Orchestrator can't connect to user_data

**Symptoms:**
```
Connection error: database "user_data" does not exist
```

**Check:**
1. Is USER_DB_URL set?
   ```bash
   docker exec capstone-orchestrator env | grep USER_DB_URL
   ```

**Solution:** Update docker-compose.yml or .env file

## Migration Status

### ✅ Completed
- Docker compose configuration
- .env and .env.example files
- Database init scripts renamed
- Terraform RDS configuration
- Terraform ECS task definitions
- MCP server config comments
- Documentation

### 🔄 Not Yet Started (Future Work)
- Orchestrator code (needs USER_DB_URL implementation)
- Frontend Cognito integration
- JWT verification middleware
- User identity mapping queries

## Sign-off Checklist

Before merging `feature/user-authentication`:

- ✅ All database names updated (patient_data, user_data)
- ✅ Docker compose points to correct databases
- ✅ .env file updated with new database names
- ✅ Terraform creates correct connection strings
- ✅ Init scripts connect to correct databases
- ✅ MCP server code has no hardcoded database names
- ✅ Cognito environment variables added to orchestrator
- ✅ Documentation complete and accurate
- ⬜ Local Docker test passed (run commands above)
- ⬜ Terraform validation passed

## Next Steps

1. **Test Locally:**
   ```bash
   cd infra/docker
   docker compose down -v
   docker compose up -d
   # Run validation tests above
   ```

2. **Merge to Development:**
   - Create PR from feature/user-authentication → development
   - Have teammate review
   - Merge and deploy

3. **Deploy to Cloud:**
   - Pipeline runs terraform apply
   - Manual RDS initialization (one-time)
   - Deploy containers

4. **Implement Authentication:**
   - Frontend: AWS Amplify integration
   - Backend: JWT verification middleware
   - Backend: User database queries
