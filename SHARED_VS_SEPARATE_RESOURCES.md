# DEV vs PROD: Shared and Separate Resources

## Overview
This document clarifies which AWS resources are shared between DEV and PROD environments and which are duplicated.

## ✅ Shared Resources (Single Instance for Both Environments)

### 1. AWS Cognito
- **User Pool**: `capstone-shared-user-pool`
- **User Pool Client**: `shared-chat-ui-client`
- **User Pool Domain**: `us-east-1xbinef5ou`
- **User Groups**: `admins`, `users`
- **Test Users**: `sysadmin`, `testuser`

**Why Shared:**
- Simplifies user management for capstone project
- Same credentials work in both environments
- Reduces AWS cost (Cognito is free for light usage)
- Easier testing workflow

**Implications:**
- Creating/deleting users affects both environments
- Password policy changes affect both environments
- Authentication configuration is unified

### 2. VPC & Networking
- **VPC**: `capstone-dev-vpc` (shared group VPC)
- **Subnets**: All subnets in the shared VPC

**Why Shared:**
- Pre-existing VPC setup
- Cost optimization (VPC peering not needed)
- Simplified network architecture

**Note:** This is a VPC-level share, but each environment gets its own:
- Security Groups (isolated per environment)
- Load Balancers (DEV and PROD ALBs are separate)

### 3. Terraform S3 Backend Bucket
- **Bucket**: `capstone-dev-terraform`
- **DEV State**: `dev/terraform.tfstate`
- **PROD State**: `prod/terraform.tfstate`

**Why Shared:**
- Single bucket, separate state files (isolated by key prefix)
- Centralized state management

## ❌ Separate Resources (Duplicated per Environment)

### 1. RDS PostgreSQL Database
- **DEV**: `healthcare-ai-dev-db`
- **PROD**: `healthcare-ai-prod-db`

**Why Separate:**
- Data isolation (dev data ≠ prod data)
- Testing/development doesn't affect production
- Different backup/retention policies
- Production data security

**Configuration Differences:**
- Same instance class (db.t3.micro) for capstone
- Separate credentials (different `db_password`)
- DEV: `skip_final_snapshot = true`
- PROD: Should enable automated backups

### 2. ECS Clusters
- **DEV**: `healthcare-ai-dev-cluster`
- **PROD**: `healthcare-ai-prod-cluster`

**Why Separate:**
- Independent scaling
- Isolated deployments (dev changes don't affect prod)
- Resource sizing differences (prod has 2x CPU/memory)

### 3. ECR Repositories
- **DEV**:
  - `healthcare-ai/dev/chat-ui`
  - `healthcare-ai/dev/llm-orchestrator`
  - `healthcare-ai/dev/mcp-server`
- **PROD**:
  - `healthcare-ai/prod/chat-ui`
  - `healthcare-ai/prod/llm-orchestrator`
  - `healthcare-ai/prod/mcp-server`

**Why Separate:**
- Image versioning isolation
- Dev images tagged separately from prod
- Prevents accidental prod deployment of dev images

### 4. ECS Services & Tasks
- **DEV**: 3 services (chat-ui, orchestrator, mcp-server) - 256 CPU / 512 MB
- **PROD**: 3 services (chat-ui, orchestrator, mcp-server) - 512 CPU / 1024 MB

**Why Separate:**
- Different resource allocations
- Independent scaling policies
- Isolated task executions

### 5. Application Load Balancers
- **DEV**: `healthcare-ai-dev-alb` → `medai.selucapstone.com`
- **PROD**: `healthcare-ai-prod-alb` → `medai-prod.selucapstone.com`

**Why Separate:**
- Different domains
- Separate SSL certificates
- Independent traffic routing
- Isolated health checks

### 6. Security Groups
- **DEV**: Environment-specific security groups
- **PROD**: Environment-specific security groups

**Why Separate:**
- Network isolation
- Different access rules if needed

### 7. CloudWatch Log Groups
- **DEV**: `/ecs/healthcare-ai-dev/*`
- **PROD**: `/ecs/healthcare-ai-prod/*`

**Why Separate:**
- Log isolation
- Different retention policies (both 7 days currently)
- Easier debugging (no log interleaving)

### 8. Service Discovery Namespaces
- **DEV**: `healthcare-ai-dev.local`
- **PROD**: `healthcare-ai-prod.local`

**Why Separate:**
- Internal DNS isolation
- Environment-specific service URLs

## 🤔 Could Be Shared (But Currently Aren't)

### AWS Bedrock Knowledge Base
- **Current**: Can be same KB ID or different
- **Configured in**: `prod.tfvars` / `terraform.tfvars`

**Decision Point:**
- **Same KB**: Production and dev use same RAG data (simpler)
- **Different KB**: Production has curated data, dev has test data (more realistic)

**Current Default**: Same KB ID (`XMHIUA8DXU`) in both environments

## Summary Table

| Resource | Shared? | DEV Name | PROD Name | Rationale |
|----------|---------|----------|-----------|-----------|
| Cognito User Pool | ✅ Yes | shared | shared | User management simplicity |
| VPC | ✅ Yes | capstone-dev-vpc | capstone-dev-vpc | Pre-existing infrastructure |
| RDS Database | ❌ No | healthcare-ai-dev-db | healthcare-ai-prod-db | Data isolation |
| ECS Cluster | ❌ No | healthcare-ai-dev-cluster | healthcare-ai-prod-cluster | Deployment isolation |
| ECR Repos | ❌ No | healthcare-ai/dev/* | healthcare-ai/prod/* | Image versioning |
| Load Balancer | ❌ No | healthcare-ai-dev-alb | healthcare-ai-prod-alb | Traffic isolation |
| Bedrock KB | 🤷 Optional | Configurable | Configurable | Project decision |

## Cost Implications

**Shared Resources (No Additional Cost):**
- Cognito: Free tier covers both
- VPC: No additional cost

**Duplicated Resources (2x Cost):**
- RDS: ~$15/mo × 2 = ~$30/mo
- ECS Fargate: ~$20-30/mo × 2 = ~$40-60/mo (prod uses more resources)
- ALB: ~$20/mo × 2 = ~$40/mo
- **Total Additional Cost**: ~$50-100/mo for PROD environment

## Security Considerations

**Shared Cognito:**
- ⚠️ User in DEV = User in PROD
- ⚠️ Compromised dev credentials = Compromised prod credentials
- ✅ For capstone project: acceptable tradeoff
- ❌ For real production: Would use separate Cognito pools

**Mitigation:**
- Use different IAM roles for DEV/PROD ECS tasks
- Separate RDS databases prevent data cross-contamination
- Network isolation via security groups
