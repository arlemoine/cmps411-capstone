## RDS Database Setup for Dual-Database Architecture

## Overview

The application uses two PostgreSQL databases:
- **patient_data**: Clinical patient records (accessed by MCP server)
- **user_data**: Application users and chat history (accessed by orchestrator)

Local Docker automatically creates both databases via `init/00-create-databases.sql`. 

**RDS requires manual database creation** - AWS RDS only creates the initial database specified in Terraform (`postgres`). The two application databases must be created manually after RDS provisioning.

## One-Time RDS Setup

### Step 1: Apply Terraform

```bash
cd infra/terraform
terraform apply
```

This creates:
- RDS PostgreSQL instance with initial database `postgres`
- Cognito user pool and client
- ECS task definitions with correct database URLs

### Step 2: Get RDS Endpoint

```bash
terraform output rds_endpoint
# Output: healthcare-ai-dev-db.xxxxx.us-east-1.rds.amazonaws.com:5432
```

### Step 3: Connect to RDS

```bash
# Install psql if not available
# Fedora: sudo dnf install postgresql

# Connect using master credentials
psql -h $(terraform output -raw rds_endpoint | cut -d: -f1) \
     -U dbadmin \
     -d postgres

# Enter password when prompted (set in terraform.tfvars)
```

### Step 4: Create Databases

From the psql prompt:

```sql
-- Run the init script
\i rds-init.sql

-- Or manually:
CREATE DATABASE patient_data;
CREATE DATABASE user_data;
```

### Step 5: Initialize patient_data Schema

```bash
# Connect to patient_data
psql -h $(terraform output -raw rds_endpoint | cut -d: -f1) \
     -U dbadmin \
     -d patient_data

# From psql, run schema and seed
\i ../../docker/init/01-schema-patients.sql
\i ../../docker/init/02-seed-patients.sql
```

### Step 6: Initialize user_data Schema

```bash
# Connect to user_data
psql -h $(terraform output -raw rds_endpoint | cut -d: -f1) \
     -U dbadmin \
     -d user_data

# From psql, run schema
\i ../../docker/init/03-schema-users.sql
```

### Step 7: Verify

```bash
# List databases
psql -h $(terraform output -raw rds_endpoint | cut -d: -f1) \
     -U dbadmin \
     -d postgres \
     -c "\l"

# Should show:
# - postgres (default)
# - patient_data (clinical data)
# - user_data (app users)
```

## Connection Strings

After setup, ECS tasks use these connection strings (automatically configured in Terraform):

**MCP Server:**
```
postgresql://dbadmin:PASSWORD@RDS_ENDPOINT/patient_data
```

**Orchestrator:**
```
postgresql://dbadmin:PASSWORD@RDS_ENDPOINT/user_data
```

## Troubleshooting

### Can't connect to RDS

**Issue:** Connection times out

**Solutions:**
1. Check security group allows your IP:
   ```bash
   # Get your public IP
   curl ifconfig.me
   
   # Update security group in AWS Console:
   # EC2 > Security Groups > healthcare-ai-dev-rds-sg
   # Add inbound rule: PostgreSQL (5432) from your IP
   ```

2. Verify RDS is publicly accessible (dev only):
   ```bash
   aws rds describe-db-instances \
     --db-instance-identifier healthcare-ai-dev-db \
     --query 'DBInstances[0].PubliclyAccessible'
   ```

### Database already exists

**Issue:** `CREATE DATABASE` fails with "already exists"

**Solution:** Check if it was already created:
```sql
\l  -- List all databases
```

### Wrong password

**Issue:** Authentication failed

**Solution:** Password is in `terraform.tfvars` (not committed):
```bash
grep db_password infra/terraform/terraform.tfvars
```

### Schema files not found

**Issue:** `\i` command can't find file

**Solution:** Use absolute path or run from correct directory:
```bash
# From infra/terraform/
psql ... -f ../../infra/docker/init/01-schema-patients.sql
```

## Differences from Local Docker

| Aspect | Local Docker | RDS Production |
|--------|-------------|----------------|
| Database creation | Automatic via `00-create-databases.sql` | Manual via `rds-init.sql` |
| Schema initialization | Automatic via numbered scripts | Manual via psql |
| Access | localhost:5432 | RDS endpoint (requires security group) |
| Credentials | `.env` file | AWS Secrets Manager (future) |
| Backup | `docker compose down -v` | RDS automated backups |

## Migration Strategy

**Current (v1):** Manual database creation
**Future (v2):** Lambda function to run init scripts automatically after RDS creation
**Future (v3):** Use Alembic migrations for schema versioning

## Security Notes

- **Never commit RDS password** - stored in `terraform.tfvars` (gitignored)
- **Production:** Use AWS Secrets Manager for credentials
- **Production:** Disable public accessibility, use VPN or bastion host
- **Production:** Enable encryption at rest and in transit
- **Production:** Configure automated backups and retention

## Related Files

- `variables.tf` - Database configuration variables
- `main.tf` - RDS instance and ECS task definitions
- `rds-init.sql` - Database creation script
- `../docker/init/` - Schema and seed scripts
