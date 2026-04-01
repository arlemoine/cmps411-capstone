# RDS Database Setup for CI/CD Pipelines

## Overview

The application uses two PostgreSQL databases:
- **patient_data**: Clinical patient records (accessed by MCP server)
- **user_data**: Application users and chat history (accessed by orchestrator)

**Important for CI/CD:** Database initialization is a **one-time manual step** performed outside the Terraform automation pipeline. This is intentional because:

1. RDS instances are rarely destroyed/recreated (persistent infrastructure)
2. Automated provisioners from CI/CD agents have security/networking challenges
3. Database initialization is a one-time setup, not part of regular deployments
4. Manual execution provides visibility and control over data loading

## Setup Flow

```
Pipeline Run #1:
  terraform apply → Creates RDS (empty)
  Pipeline pauses
  ↓
Manual Step (one-time):
  Developer runs initialization → Loads schemas/data
  ↓
Pipeline Run #2+:
  terraform apply → Updates infrastructure (RDS already initialized)
```

## One-Time Initialization (Per Environment)

Run this **once** after the first `terraform apply` that creates a new RDS instance.

### Prerequisites

Install PostgreSQL client tools:

```bash
# Fedora
sudo dnf install postgresql

# Ubuntu/Debian
sudo apt install postgresql-client

# macOS
brew install postgresql

# Windows (WSL)
sudo apt install postgresql-client
```

### Step 1: Get RDS Endpoint

After Terraform creates RDS:

```bash
cd infra/terraform
terraform output rds_endpoint
# Output: healthcare-ai-dev-db.xxxxx.us-east-1.rds.amazonaws.com:5432
```

### Step 2: Verify Network Access

Your IP must be whitelisted to access RDS:

```bash
# Get your public IP
curl ifconfig.me

# Add to security group (if needed)
# AWS Console → EC2 → Security Groups → healthcare-ai-dev-rds-sg
# Add inbound rule: PostgreSQL (5432) from YOUR_IP/32
```

**Note:** For CI/CD agents, this is why we DON'T automate - agent IPs vary and shouldn't have direct RDS access.

### Step 3: Connect to RDS

```bash
# Extract hostname (remove :5432 port)
export RDS_HOST=$(terraform output -raw rds_endpoint | cut -d: -f1)

# Connect to default postgres database
psql -h $RDS_HOST -U dbadmin -d postgres
# Enter password when prompted (from terraform.tfvars)
```

### Step 4: Create Databases

From the psql prompt:

```sql
-- Create patient_data database
CREATE DATABASE patient_data
  WITH
  OWNER = dbadmin
  ENCODING = 'UTF8'
  TEMPLATE = template0;

-- Create user_data database
CREATE DATABASE user_data
  WITH
  OWNER = dbadmin
  ENCODING = 'UTF8'
  TEMPLATE = template0;

-- List databases to verify
\l

-- Exit
\q
```

### Step 5: Load patient_data Schema and Seed Data

```bash
# Navigate to terraform directory
cd infra/terraform

# Load patient schema
psql -h $RDS_HOST -U dbadmin -d patient_data \
  -f ../docker/init/01-schema-patients.sql

# Load patient seed data (999 patients - takes ~30 seconds)
psql -h $RDS_HOST -U dbadmin -d patient_data \
  -f ../docker/init/02-seed-patients.sql
```

### Step 6: Load user_data Schema

```bash
# Load user authentication schema
psql -h $RDS_HOST -U dbadmin -d user_data \
  -f ../docker/init/03-schema-users.sql
```

### Step 7: Verify Initialization

```bash
# Check patient data
psql -h $RDS_HOST -U dbadmin -d patient_data -c "SELECT COUNT(*) FROM patients;"
# Should return: 999

# Check user tables
psql -h $RDS_HOST -U dbadmin -d user_data -c "\dt"
# Should list: users, user_identities, conversations, messages, bookmarks, user_activity_log
```

### Step 8: Document Completion

Update your deployment notes that RDS has been initialized. Future `terraform apply` runs won't affect the data.

## CI/CD Pipeline Integration

### Azure DevOps Pipeline Setup

Your pipeline should:

1. **Run Terraform** - Creates/updates infrastructure
2. **Manual Gate** - First deployment only, wait for DB init
3. **Deploy Containers** - Push to ECS after DB is ready

Example `.pipelines/deploy-infrastructure.yml`:

```yaml
stages:
- stage: Terraform
  jobs:
  - job: Apply
    steps:
    - script: terraform init
    - script: terraform apply -auto-approve
    
- stage: DatabaseInitialization
  # Manual approval gate - only needed on first run
  jobs:
  - job: WaitForManualInit
    pool: server
    steps:
    - task: ManualValidation@0
      inputs:
        instructions: |
          RDS has been created. If this is the first deployment:
          1. Follow steps in infra/terraform/RDS_SETUP.md
          2. Initialize databases manually
          3. Approve this step when complete
          
          If RDS was already initialized, approve immediately.

- stage: DeployContainers
  dependsOn: DatabaseInitialization
  jobs:
  - job: PushToECS
    steps:
    - script: docker build && docker push
    - script: aws ecs update-service ...
```

### Why Not Automate in Pipeline?

**Security:**
- CI/CD agents shouldn't have direct database access
- Agents run on shared infrastructure with changing IPs
- Principle of least privilege - agents deploy code, not manage data

**Reliability:**
- Database initialization is one-time, not idempotent
- Failed automation could corrupt seed data
- Manual execution provides checkpoint and verification

**Best Practice:**
- Infrastructure (RDS instance) = Terraform automated
- Data (schemas, seeds) = One-time manual setup
- Application code = CI/CD automated
- Schema changes = Database migration tools (future: Alembic)

## When to Repeat This Process

You only need to initialize RDS in these scenarios:

- ✅ Creating a new environment (first time dev setup)
- ✅ Creating staging/production environments
- ✅ Disaster recovery (RDS restored from backup needs schema verification)
- ❌ Regular deployments (data persists across deployments)
- ❌ Code changes (doesn't affect database)
- ❌ Terraform updates (RDS instance isn't destroyed)

## Troubleshooting

### Can't connect to RDS

**Issue:** Connection times out

**Solutions:**
1. Verify security group allows your IP
2. Check RDS is in correct VPC
3. Verify RDS is publicly accessible (dev environment)
4. Test with: `nc -zv $RDS_HOST 5432`

### Authentication failed

**Issue:** Password incorrect

**Solution:** Password is in `terraform.tfvars`:
```bash
grep db_password infra/terraform/terraform.tfvars
```

### Database already exists

**Issue:** `CREATE DATABASE` fails

**Solution:** Database was already created. Check with `\l` and skip to loading schemas.

### Schema load fails

**Issue:** Tables already exist

**Solution:** Tables were already created. Safe to skip or drop/recreate:
```sql
-- Be careful - this deletes data!
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
-- Then rerun schema files
```

### Seed data is slow

**Issue:** 02-seed-patients.sql takes minutes

**Solution:** This is normal. 999 patients with related records = ~30 seconds over network. Progress is not shown but file is processing.

## Alternative: Lambda-Based Initialization (Future)

For fully automated initialization, consider:

1. **Lambda function** with init SQL files
2. **Triggered by CloudWatch event** after RDS creation
3. **Runs in VPC** with access to RDS
4. **One-time execution** via Terraform trigger

This requires additional infrastructure (Lambda, IAM roles, VPC config) and is overkill for a capstone project. Recommended for production systems with frequent environment creation.

## Connection Strings (Post-Initialization)

After setup, ECS tasks use these connection strings (automatically configured in Terraform):

**MCP Server:**
```
postgresql://dbadmin:PASSWORD@RDS_ENDPOINT/patient_data
```

**Orchestrator:**
```
postgresql://dbadmin:PASSWORD@RDS_ENDPOINT/user_data
```

## Related Files

- `variables.tf` - Database configuration
- `main.tf` - RDS instance and ECS task definitions
- `rds-init.sql` - Manual init script (SQL commands only)
- `../docker/init/*.sql` - Schema and seed scripts
- `.pipelines/` - CI/CD pipeline definitions
