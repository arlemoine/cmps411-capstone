# Production Environment Setup Guide

## Overview
This guide covers setting up the production environment on AWS after creating the `production` branch.

## Prerequisites
- [ ] Production branch created from `development`
- [ ] ADO pipeline configured for production branch
- [ ] AWS credentials configured in ADO as secret variables
- [ ] Production database password generated (strong, unique)

## Branch Strategy
```
development (DEV) → production (PROD)
```
- **DEV**: Continuous deployment on every merge to `development`
- **PROD**: Deployment only via merges from `development` → `production`

## Step 1: Create Production Branch
```bash
# From development branch
git checkout development
git pull origin development
git checkout -b production
git push -u origin production
```

## Step 2: Configure Branch Policies (ADO)
1. Navigate to ADO → Repos → Branches
2. Set branch policies on `production`:
   - Require pull request reviews (min 2 approvers)
   - Require build validation (production pipeline)
   - Only allow merges from `development` branch

## Step 3: Configure Pipeline Secrets (ADO)
Navigate to Pipelines → Library → Create Variable Group: `prod-secrets`

Add the following secret variables:
- `AWS_ACCESS_KEY_ID` (production AWS credentials)
- `AWS_SECRET_ACCESS_KEY` (production AWS credentials)
- `DB_PASSWORD` (strong production password - NOT "devpass123")

Link variable group to `azure-pipelines-prod-deploy.yml`

## Step 4: Terraform State Setup
The S3 backend is already configured. Production state will be stored at:
```
s3://capstone-dev-terraform/prod/terraform.tfstate
```

**Note**: Backend config in `main.tf` now uses CLI flags instead of hardcoded values.

## Step 5: Infrastructure Considerations

### Production-Specific Resources
The following will be created in production (with `prod` environment tag):
- **ECS Cluster**: `healthcare-ai-prod-cluster`
- **ECR Repositories**:
  - `healthcare-ai/prod/chat-ui`
  - `healthcare-ai/prod/llm-orchestrator`
  - `healthcare-ai/prod/mcp-server`
- **RDS Instance**: `healthcare-ai-prod-db` (PostgreSQL) - **Separate from DEV**
- **ALB**: `healthcare-ai-prod-alb`
- **VPC/Networking**: Uses shared group VPC (tagged `capstone-dev-vpc`)

### Shared Resources (Used by Both DEV and PROD)
- **Cognito User Pool**: `capstone-shared-user-pool` - Single authentication pool
- **Cognito Client**: Configured with callback URLs for both environments
- **User Accounts**: Same users (sysadmin, testuser) can log into DEV or PROD

### Resource Sizing (prod.tfvars)
- CPU: 512 units (0.5 vCPU) - 2x DEV
- Memory: 1024 MB (1 GB) - 2x DEV

### DNS Configuration
**Action Required**: Create DNS record in Route53/DNS provider:
- Domain: `medai-prod.selucapstone.com`
- Type: CNAME
- Value: `<production-alb-dns-name>` (from Terraform output after first deploy)

### SSL Certificate
**Action Required**: Request/import ACM certificate for production domain:
1. AWS Console → Certificate Manager → Request Certificate
2. Domain: `medai-prod.selucapstone.com`
3. Validation: DNS (add CNAME record)
4. Update `networking.tf` line 129 with new certificate ARN

Current dev cert ARN (update for prod):
```
arn:aws:acm:us-east-1:387197481800:certificate/e3706d7c-dc53-42d4-ac29-86c35d6dc7dd
```

## Step 6: First Production Deployment

### Manual Terraform Init (if needed)
```bash
cd infra/terraform
terraform init \
  -backend-config="bucket=capstone-dev-terraform" \
  -backend-config="key=prod/terraform.tfstate" \
  -backend-config="region=us-east-1"
```

### Trigger Pipeline
1. Merge `development` → `production` (via PR)
2. Pipeline auto-triggers
3. Monitor deployment in ADO Pipelines

## Step 7: Post-Deployment Verification
- [ ] ECS services healthy (3/3 tasks running)
- [ ] ALB health checks passing
- [ ] Database connectivity verified
- [ ] DNS resolving to production ALB
- [ ] HTTPS working with valid certificate
- [ ] Cognito authentication functional
- [ ] Bedrock KB accessible

## Environment Variables (Production)
Orchestrator container receives:
- `MCP_SERVER_URL`: Internal service discovery URL
- `USER_DB_URL`: Production RDS connection string
- `COGNITO_*`: Production Cognito pool/client IDs
- `DEV_MODE`: `"true"` (update to `"false"` for production hardening)
- `BEDROCK_MODEL_ID`: `us.anthropic.claude-sonnet-4-6`
- `BEDROCK_KB_ID`: Production KB ID (may differ from dev)

## Rollback Procedure
If production deployment fails:
```bash
# Revert production branch to previous commit
git checkout production
git reset --hard HEAD~1
git push --force origin production
```

**Note**: Force push to production should be restricted and require approval.

## Monitoring & Logging
- **CloudWatch Logs**: `/ecs/healthcare-ai-prod/*`
- **Retention**: 7 days (consider increasing for prod)
- **Alarms**: TODO - Set up CloudWatch alarms for:
  - ECS service unhealthy tasks
  - RDS connection failures
  - ALB 5xx errors
  - High latency

## Security Hardening (TODO)
- [ ] Rotate production database credentials
- [ ] Enable RDS automated backups (7-day retention minimum)
- [ ] Enable VPC Flow Logs
- [ ] Configure WAF rules on ALB
- [ ] Set up GuardDuty
- [ ] Enable CloudTrail logging
- [ ] Review security group rules (principle of least privilege)
- [ ] Set `DEV_MODE=false` in orchestrator

## Cost Considerations
Production environment will incur additional AWS costs:
- RDS instance (t3.micro + storage)
- ECS Fargate tasks (3 tasks at 0.5 vCPU, 1GB RAM)
- ALB (hourly + LCU charges)
- Data transfer
- Bedrock API calls

Estimate: ~$50-100/month (varies by usage)
