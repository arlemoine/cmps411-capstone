# Database Architecture

## Overview

The Healthcare AI application uses a single PostgreSQL instance with **two separate databases** for logical separation of concerns.

## Database Structure

```
PostgreSQL Instance (port 5432)
├── patient_data      # Clinical patient records
└── user_data         # Application users and their data
```

## patient_data Database

**Purpose:** Clinical patient information (HIPAA-regulated data)

**Tables:**
- `patients` - Patient demographics and contact info
- `diagnoses` - Patient diagnoses (ICD-10 codes)
- `medications` - Prescribed medications
- `encounters` - Healthcare visits and encounters
- `lab_results` - Laboratory test results
- `vitals` - Vital signs measurements
- `allergies` - Patient allergies
- `immunizations` - Vaccination records
- `procedures` - Medical procedures
- `documents` - Clinical documents/notes

**Accessed by:** MCP server (port 8000)

**Schema:** `infra/docker/init/01-schema-patients.sql`

**Seed Data:** `infra/docker/init/02-seed-patients.sql` (999 synthetic patients)

**Connection String:**
```
postgresql+asyncpg://dev:devpass@database:5432/patient_data
```

## user_data Database

**Purpose:** Application user accounts, preferences, and activity

**Tables:**
- `users` - Internal user accounts (YOUR stable user IDs)
- `user_identities` - Maps auth providers (Cognito) to users
- `conversations` - Chat conversation history
- `messages` - Individual chat messages
- `bookmarks` - User-saved conversations
- `user_activity_log` - Security and audit logging

**Accessed by:** LLM Orchestrator (port 8080)

**Schema:** `infra/docker/init/03-schema-users.sql`

**Connection String:**
```
postgresql://dev:devpass@database:5432/user_data
```

## Why Two Databases?

### Separation of Concerns

**patient_data:**
- Clinical records (highly regulated)
- HIPAA compliance requirements
- Different backup/retention policies
- Accessed by MCP tools only
- Read-heavy workload

**user_data:**
- Application-level data
- User authentication mapping
- Chat history and preferences
- Write-heavy workload (active users)
- Different scaling needs

### Benefits

1. **Security Isolation**
   - Clinical data in separate database
   - Different access controls per database
   - Easier to audit access

2. **Compliance**
   - Clinical data can have stricter backup policies
   - User data can be purged independently
   - Easier to demonstrate separation for audits

3. **Performance**
   - Independent connection pools
   - Different tuning for read vs write workloads
   - Can scale databases independently

4. **Backup/Recovery**
   - Clinical data: long retention, frequent backups
   - User data: shorter retention, less frequent backups
   - Restore one without affecting the other

5. **Development**
   - Can reset user_data without losing patient data
   - Easier to test authentication changes
   - Clearer separation in code

## Initialization

When you run `docker compose up` for the first time:

1. **00-create-databases.sql** - Creates both databases
2. **01-schema-patients.sql** - Connects to `patient_data` and creates tables
3. **02-seed-patients.sql** - Inserts 999 synthetic patients into `patient_data`
4. **03-schema-users.sql** - Connects to `user_data` and creates tables

Scripts run in alphabetical order due to numbering.

## Connection Configuration

### Local Development (.env)

```bash
# Patient database (MCP server)
DATABASE_URL=postgresql+asyncpg://dev:devpass@database:5432/patient_data

# User database (orchestrator)
USER_DB_URL=postgresql://dev:devpass@database:5432/user_data
```

### Docker Compose

```yaml
services:
  mcp-server:
    environment:
      - DATABASE_URL=postgresql+asyncpg://dev:devpass@database:5432/patient_data
  
  llm-orchestrator:
    environment:
      - USER_DB_URL=postgresql://dev:devpass@database:5432/user_data
  
  database:
    environment:
      POSTGRES_DB: postgres  # Default database for init scripts
      POSTGRES_USER: dev
      POSTGRES_PASSWORD: devpass
```

## Production (AWS RDS)

Same RDS instance, two databases:

```
RDS Instance: healthcare-ai-dev-rds.xxxxx.us-east-1.rds.amazonaws.com
├── patient_data
└── user_data
```

**Terraform:** Both databases created via RDS parameter groups or manual SQL.

**Connection:** Same endpoint, different database names in connection strings.

## Database Operations

### List Databases

```bash
docker exec capstone-database psql -U dev -c "\l"
```

### Connect to patient_data

```bash
docker exec -it capstone-database psql -U dev -d patient_data
```

### Connect to user_data

```bash
docker exec -it capstone-database psql -U dev -d user_data
```

### Check Table Counts

```bash
# Patient data
docker exec capstone-database psql -U dev -d patient_data -c "SELECT COUNT(*) FROM patients;"

# User data
docker exec capstone-database psql -U dev -d user_data -c "SELECT COUNT(*) FROM users;"
```

### Reset Databases

```bash
# This wipes ALL data including both databases
docker compose down -v

# Restart - databases will be recreated from init scripts
docker compose up -d
```

### Reset Only User Data

```bash
docker exec capstone-database psql -U dev -d user_data -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"

# Restart to re-run init scripts
docker compose restart database
```

## Naming Conventions

**Why underscores instead of hyphens?**
- `patient_data` ✓ (no quotes needed)
- `patient-data` ✗ (requires quotes everywhere: `"patient-data"`)

PostgreSQL identifiers with hyphens must be quoted in all SQL statements, which is error-prone.

## Migration from Old Names

**Old (before 2026-04-01):**
- `healthcare` → clinical data
- `healthcare_users` → user data

**New (after 2026-04-01):**
- `patient_data` → clinical data
- `user_data` → user data

Clearer naming that indicates content rather than project name.

## Related Documentation

- [Authentication Architecture](concepts/authentication.md) - Why user_data uses identity mapping
- [Infrastructure Guide](components/infra.md) - Database setup and management
- [Setup Guide](setup.md) - Getting started with Docker

## Schema Files

```
infra/docker/init/
├── 00-create-databases.sql    # Creates patient_data and user_data
├── 01-schema-patients.sql              # patient_data schema (15 tables)
├── 02-seed-patients.sql           # patient_data seed data (999 patients)
└── 03-schema-users.sql         # user_data schema (6 tables)
```

## Common Questions

**Q: Why not use schemas instead of databases?**
A: Databases provide stronger isolation. Easier to set different backup policies, connection limits, and access controls.

**Q: Can I query across databases?**
A: Yes, but avoid it. Use `dblink` extension if needed: `SELECT * FROM dblink('dbname=patient_data', 'SELECT...')`. Better to keep queries within their database.

**Q: How do I backup just one database?**
```bash
# Backup patient_data
docker exec capstone-database pg_dump -U dev patient_data > patient_data_backup.sql

# Restore
docker exec -i capstone-database psql -U dev -d patient_data < patient_data_backup.sql
```

**Q: Do both databases share connection limits?**
A: Yes, at the PostgreSQL instance level. Configure `max_connections` in postgresql.conf if needed.

**Q: Can I scale them independently?**
A: Not in current setup (same instance). For true independent scaling, use separate RDS instances. Current architecture optimizes for cost over independent scaling.
