## RDS Database Setup for Dual-Database Architecture

## Overview

The application uses two PostgreSQL databases:
- **patient_data**: Clinical patient records (accessed by MCP server)
- **user_data**: Application users and chat history (accessed by orchestrator)

Local Docker automatically creates both databases via `init/00-create-databases.sql`. 

**RDS initialization is now AUTOMATIC** via `rds-provision.tf`. When you run `terraform apply`, Terraform will:
1. Create the RDS instance
2. Wait for it to be ready
3. Automatically create `patient_data` and `user_data` databases
4. Load all schemas and seed data

**Requirements:** You must have `psql` installed locally for the provisioner to work.

## Automatic RDS Setup (Default)

### Prerequisites

Install PostgreSQL client tools (for `psql` command):

```bash
# Fedora
sudo dnf install postgresql

# Ubuntu/Debian
sudo apt install postgresql-client

# macOS
brew install postgresql
```

### Step 1: Apply Terraform

```bash
cd infra/terraform
terraform apply
```

Terraform will automatically:
1. Create RDS PostgreSQL instance
2. Create Cognito user pool and client
3. Wait 30 seconds for RDS to be ready
4. Create `patient_data` database
5. Create `user_data` database
6. Load patient schema (`01-schema-patients.sql`)
7. Load patient seed data (`02-seed-patients.sql` - 999 patients)
8. Load user schema (`03-schema-users.sql`)

**Note:** The seed data load may take 30-60 seconds due to 999 patient records.

### Step 2: Verify

```bash
# Check output
terraform output rds_initialization_status

# Connect and verify databases
terraform output rds_endpoint
psql -h <ENDPOINT> -U dbadmin -d postgres -c "\l"
```

You should see `patient_data` and `user_data` in the database list.

## Manual RDS Setup (Fallback)

If automatic provisioning fails or you need to re-run initialization:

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

### Manual Step 7: Verify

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

## Troubleshooting Automatic Provisioning

### Provisioner fails with "psql: command not found"

**Issue:** PostgreSQL client not installed

**Solution:** Install psql (see Prerequisites above)

### Provisioner fails with "connection refused"

**Issue:** RDS not ready yet or security group blocks connection

**Solutions:**
1. Increase sleep time in `rds-provision.tf` (change `sleep 30` to `sleep 60`)
2. Check security group allows your IP
3. Run manual setup as fallback

### Provisioner fails with "database already exists"

**Issue:** Databases were already created (rerunning terraform)

**Solution:** This is expected and safe. The `|| echo` in the script prevents errors.

### Want to skip automatic provisioning?

**Solution:** Comment out or remove `rds-provision.tf` file, then use manual setup.

### Need to re-run initialization?

**Solution:**
```bash
# Taint the resource to force re-run
terraform taint terraform_data.rds_init

# Apply again
terraform apply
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
