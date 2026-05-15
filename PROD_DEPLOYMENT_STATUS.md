# Production Environment Deployment - Status Report
**Date**: 2026-04-24
**Status**: 80% Complete - Awaiting AWS SSL Certificate Request

---

## ✅ Completed

### 1. Infrastructure Configuration
- ✅ Production Terraform configuration (`prod.tfvars`)
  - 2x resource allocation vs DEV (512 CPU / 1024 MB memory)
  - Separate state file: `prod/terraform.tfstate`
- ✅ Production deployment pipeline (`azure-pipelines-prod-deploy.yml`)
  - Triggers only on `production` branch
  - Isolated from DEV pipeline
- ✅ Environment-agnostic Terraform backend
  - DEV and PROD use separate state files in same S3 bucket
  
### 2. Shared Cognito Configuration
- ✅ Single Cognito user pool for both environments
- ✅ Callback URLs configured for:
  - `http://localhost:3000` (local dev)
  - `https://medai.selucapstone.com` (DEV)
  - `https://medai-prod.selucapstone.com` (PROD)
- ✅ **No data loss** - Existing users preserved (sysadmin, testuser)
- ✅ Validated: DEV pipeline ran successfully with only URL updates

### 3. Resource Separation
**Duplicated per environment:**
- RDS PostgreSQL databases (isolated data)
- ECS clusters and services
- ECR repositories
- Application Load Balancers
- Security groups

**Shared across environments:**
- Cognito user pool (same login for DEV/PROD)
- VPC networking (`capstone-dev-vpc`)

### 4. Pipeline Fix
- ✅ Fixed SSL certificate variable (had no default, caused 1-hour timeout)
- ✅ Added default values for DEV environment
- ✅ Verified: DEV pipeline completes successfully

### 5. Code Repository
- ✅ All changes committed to `development` branch
- ✅ Feature branch: `features/prod-terraform-provision` merged

---

## 🚧 Pending - Action Items

### BLOCKED: Requires AWS Admin Permissions

#### 1. Request Production SSL Certificate ⚠️ **CRITICAL**
**Who**: Team member with AWS Certificate Manager access  
**Where**: AWS Console → Certificate Manager (us-east-1 region)  
**What to do**:
1. Request public certificate for: `medai-prod.selucapstone.com`
2. Choose DNS validation
3. AWS will provide a CNAME record to add to DNS
4. Copy the certificate ARN after validation

**Why needed**: Production ALB requires a valid SSL certificate for HTTPS. Currently placeholder ARN in `prod.tfvars`.

**Impact if not done**: Production pipeline will fail during Terraform apply (invalid certificate ARN).

---

### 2. Update prod.tfvars with Certificate ARN
**Who**: Adriean (after certificate is issued)  
**File**: `infra/terraform/prod.tfvars` line 12  
**Change**:
```hcl
# Current (placeholder):
ssl_certificate_arn = "arn:aws:acm:us-east-1:387197481800:certificate/PROD_CERT_ARN_REPLACE_ME"

# Replace with actual ARN:
ssl_certificate_arn = "arn:aws:acm:us-east-1:387197481800:certificate/<ACTUAL_CERT_ID>"
```

---

### 3. Create Production Branch
**Who**: Adriean (after prod.tfvars updated)  
**Commands**:
```bash
git checkout development
git pull origin development
git checkout -b production
git push -u origin production
```

**Result**: Creates `production` branch that will trigger production deployments.

---

### 4. Configure Production Secrets in Azure DevOps
**Who**: Team member with ADO admin access  
**Where**: Azure DevOps → Pipelines → Library  

**Create Variable Group**: `prod-secrets`

**Required Variables** (all marked as **secret**):
- `AWS_ACCESS_KEY_ID` - Production AWS credentials
- `AWS_SECRET_ACCESS_KEY` - Production AWS credentials
- `DB_PASSWORD` - **Strong password** (NOT "devpass123")
  - Generate with: `openssl rand -base64 32`

**Security Note**: These are production secrets - must be different from DEV.

---

### 5. Configure Production Pipeline in ADO
**Who**: Team member with ADO pipeline permissions  
**Where**: Azure DevOps → Pipelines  

**Steps**:
1. Create new pipeline
2. Choose: Azure Repos Git → `spring_2026_capstone`
3. Select: Existing YAML file
4. Path: `.pipelines/azure-pipelines-prod-deploy.yml`
5. Link variable group: `prod-secrets`
6. Save (don't run yet - production branch doesn't exist)

---

### 6. First Production Deployment
**Who**: Team (after all above complete)  
**Trigger**: Merge `development` → `production`

**What happens**:
1. Production pipeline auto-triggers
2. Terraform provisions production infrastructure:
   - RDS database (`healthcare-ai-prod-db`)
   - ECS cluster (`healthcare-ai-prod-cluster`)
   - ALB (`healthcare-ai-prod-alb`)
   - 3 ECR repositories
3. Docker images built and deployed
4. ECS services start

**Expected duration**: ~15-20 minutes

---

### 7. Configure Production DNS (Post-Deployment)
**Who**: Team member with DNS access  
**When**: After first production deployment succeeds  

**Get ALB DNS name**:
- From Terraform outputs in pipeline logs
- Or from AWS Console → EC2 → Load Balancers

**Create DNS Record**:
- **Type**: CNAME
- **Name**: `medai-prod.selucapstone.com`
- **Value**: `<prod-alb-dns-name>` (e.g., `healthcare-ai-prod-alb-XXXXXXXXX.us-east-1.elb.amazonaws.com`)
- **TTL**: 300 (5 minutes)

---

## 📋 Task Checklist

- [ ] **Task 15**: Request production SSL certificate (AWS admin)
- [ ] **Task 13**: Update prod.tfvars with cert ARN (Adriean)
- [ ] **Task 11**: Create production branch (Adriean)
- [ ] **Task 12**: Set production secrets in ADO (ADO admin)
- [ ] **Task 14**: Configure production pipeline in ADO (ADO admin)
- [ ] **Task 10**: Configure production DNS (DNS admin)

---

## 🔒 Security Notes

### Production Hardening (TODO - Post-Deployment)
- [ ] Set `DEV_MODE=false` in orchestrator (currently `true`)
- [ ] Enable RDS automated backups (7-day retention)
- [ ] Configure CloudWatch alarms for:
  - Unhealthy ECS tasks
  - High RDS CPU/memory
  - ALB 5xx errors
- [ ] Review security group rules (least privilege)
- [ ] Enable VPC Flow Logs
- [ ] Set up GuardDuty (threat detection)

---

## 💰 Cost Implications

**Current (DEV only)**: ~$50-75/month

**After PROD deployment**: ~$100-150/month total
- RDS (2 instances): ~$30/mo
- ECS Fargate (6 tasks, PROD larger): ~$40-60/mo
- ALB (2 load balancers): ~$40/mo
- Data transfer + Bedrock API: Variable

**Cost savings notes**:
- Cognito shared (no additional cost)
- VPC shared (no additional cost)
- Same Bedrock KB (no duplication)

---

## 🎯 Critical Path

**To launch production today**:
1. **SSL Certificate** (blocks everything) - Need AWS admin
2. Update prod.tfvars (5 minutes)
3. Create production branch (1 minute)
4. Configure ADO secrets (5 minutes)
5. Configure ADO pipeline (5 minutes)
6. Trigger deployment (15-20 minutes)
7. Configure DNS (5 minutes)

**Total estimated time**: ~45 minutes (after SSL cert issued)

**SSL cert validation**: 5-30 minutes (DNS propagation)

---

## 📞 Meeting Discussion Points

### Questions for Team:
1. **Who has AWS Certificate Manager access?** (needed for SSL cert)
2. **Who manages DNS for selucapstone.com?** (needed for both SSL validation and prod domain)
3. **Do we use same AWS credentials for PROD?** Or separate IAM user for production?
4. **Database password policy?** Generate new secure password for production?
5. **Monitoring/alerting strategy?** CloudWatch alarms? SNS notifications?
6. **Rollback plan?** If prod deployment fails, what's the procedure?

### Decisions Needed:
- [ ] **Bedrock KB**: Use same KB as DEV or create separate production KB?
- [ ] **Backup strategy**: Enable RDS automated backups now or later?
- [ ] **Branch policies**: Require code reviews for production merges?

---

## 📖 Documentation Created

All documentation is in the repository:
- `PRODUCTION_SETUP.md` - Comprehensive setup guide
- `PROD_SETUP_SUMMARY.md` - Quick reference
- `SHARED_VS_SEPARATE_RESOURCES.md` - Resource inventory
- `infra/terraform/COGNITO_MIGRATION.md` - Cognito configuration notes
- `PROD_DEPLOYMENT_STATUS.md` - This document

---

## ✅ What Went Right

1. **No downtime** - DEV environment unaffected
2. **No data loss** - Cognito users preserved during migration
3. **Clean separation** - DEV and PROD pipelines completely isolated
4. **Pipeline fix** - Caught SSL cert timeout issue before production
5. **Validation** - Terraform plan showed only expected changes

## 🎓 Lessons Learned

1. **Variables need defaults** - Pipeline secrets are fine, but Terraform variables should have defaults to prevent interactive prompts
2. **State migration matters** - Renaming Cognito resources would have destroyed user pool; careful planning prevented data loss
3. **Test before prod** - DEV pipeline validation caught issues early
