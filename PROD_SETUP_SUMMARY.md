# Production Environment - Implementation Summary

## ✅ Completed Changes

### 1. Terraform Configuration
**Updated Files:**
- `infra/terraform/main.tf` - Backend now uses CLI flags for environment-specific state
- `infra/terraform/variables.tf` - Added `ssl_certificate_arn` and `bedrock_kb_id` variables
- `infra/terraform/terraform.tfvars` - Added SSL cert and Bedrock KB for DEV
- `infra/terraform/prod.tfvars` - **NEW** Production-specific configuration
- `infra/terraform/networking.tf` - SSL cert now uses variable
- `infra/terraform/ecs.tf` - Bedrock KB ID now uses variable

**State Management:**
- DEV: `s3://capstone-dev-terraform/dev/terraform.tfstate`
- PROD: `s3://capstone-dev-terraform/prod/terraform.tfstate`

### 2. Azure DevOps Pipeline
**Created:**
- `.pipelines/azure-pipelines-prod-deploy.yml` - Production deployment pipeline
  - Triggers on `production` branch
  - Uses `prod.tfvars` for configuration
  - Builds with production domain: `medai-prod.selucapstone.com`
  - Creates prod-tagged resources (healthcare-ai-prod-*)

### 3. Documentation
**Updated:**
- `.memories/workflows.md` - Added deployment procedures and branch strategy

**Created:**
- `PRODUCTION_SETUP.md` - Comprehensive production setup guide with:
  - Step-by-step deployment instructions
  - Branch policy recommendations
  - Security hardening checklist
  - Monitoring setup guide
  - Rollback procedures

## 🚀 Next Steps (Your Action Required)

### 1. Create Production Branch
```bash
git checkout development
git pull origin development
git checkout -b production
git push -u origin production
```

### 2. Configure Branch Policies in ADO
- Navigate to Repos → Branches → `production`
- Set: Require 2+ PR approvers
- Set: Require build validation
- Set: Only allow merges from `development`

### 3. Configure Pipeline in ADO
1. Create new pipeline from `.pipelines/azure-pipelines-prod-deploy.yml`
2. Create Variable Group: `prod-secrets`
3. Add secret variables:
   - `AWS_ACCESS_KEY_ID` (prod credentials)
   - `AWS_SECRET_ACCESS_KEY` (prod credentials)  
   - `DB_PASSWORD` (strong password - NOT devpass123)
4. Link variable group to production pipeline

### 4. Request Production SSL Certificate
1. AWS Console → Certificate Manager
2. Request certificate for: `medai-prod.selucapstone.com`
3. Use DNS validation
4. Update `infra/terraform/prod.tfvars` line 12 with new cert ARN:
   ```hcl
   ssl_certificate_arn = "arn:aws:acm:us-east-1:387197481800:certificate/<NEW_CERT_ID>"
   ```

### 5. Configure Production DNS
After first deployment, create DNS record:
- **Domain**: `medai-prod.selucapstone.com`
- **Type**: CNAME
- **Value**: `<prod-alb-dns-name>` (from Terraform output)

### 6. Bedrock Knowledge Base (Optional)
If using separate prod KB:
1. Create production Bedrock KB
2. Update `infra/terraform/prod.tfvars` line 15:
   ```hcl
   bedrock_kb_id = "<PROD_KB_ID>"
   ```

## 📊 Resource Comparison

| Resource | DEV | PROD | Shared? |
|----------|-----|------|---------|
| CPU | 256 (0.25 vCPU) | 512 (0.5 vCPU) | - |
| Memory | 512 MB | 1024 MB | - |
| Cluster | healthcare-ai-dev-cluster | healthcare-ai-prod-cluster | ❌ |
| Domain | medai.selucapstone.com | medai-prod.selucapstone.com | ❌ |
| State File | dev/terraform.tfstate | prod/terraform.tfstate | ❌ |
| RDS Database | healthcare-ai-dev-db | healthcare-ai-prod-db | ❌ |
| Cognito Pool | capstone-shared-user-pool | capstone-shared-user-pool | ✅ |
| User Accounts | sysadmin, testuser | sysadmin, testuser | ✅ |

## 🔐 Security Notes

**CRITICAL - Before First Prod Deploy:**
- [ ] Generate strong production DB password (20+ chars, alphanumeric + symbols)
- [ ] Store prod credentials in ADO as secret variables (never in code)
- [ ] Review prod.tfvars - ensure no secrets committed
- [ ] Request dedicated production SSL certificate

**Post-Deploy Security Hardening:**
- Set `DEV_MODE=false` in orchestrator (line 190 of ecs.tf)
- Enable RDS automated backups (7-day retention minimum)
- Configure CloudWatch alarms for service health
- Review security group rules (least privilege)
- Enable VPC Flow Logs
- Consider WAF rules on ALB

## 💰 Cost Estimate
Production will add approximately **$50-100/month**:
- RDS instance (t3.micro): ~$15/mo
- ECS Fargate (3 tasks): ~$20-30/mo
- ALB: ~$20/mo
- Data transfer + Bedrock API calls: Variable

## 📝 Testing First Deployment

After merging to `production` branch:
1. Monitor pipeline in ADO
2. Verify Terraform apply succeeds
3. Check ECS services: 3/3 tasks running
4. Test ALB health checks
5. Verify DNS resolution
6. Test HTTPS access
7. Verify Cognito auth flow
8. Test Bedrock KB queries

## 📞 Rollback
If deployment fails:
```bash
git checkout production
git reset --hard HEAD~1
git push --force origin production  # Requires approval
```

---

**All files ready for production deployment. Review PRODUCTION_SETUP.md for detailed instructions.**
