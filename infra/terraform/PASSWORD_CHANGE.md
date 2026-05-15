# RDS Password Changed

**Date**: 2026-04-18

## What Changed
RDS password was changed from `devpass` (too short, <8 chars) to `devpass123`.

## Files Updated
- ✅ `infra/docker/.env` - Local dev password updated
- ✅ `infra/terraform/terraform.tfvars` - Terraform variable updated
- ✅ Cloud RDS password changed via AWS CLI
- ✅ Orchestrator service restarted to pick up new password

## Action Required
**Update Azure DevOps Pipeline Variable:**

1. Go to: Azure DevOps → Pipelines → Library → Variable Groups (or Pipeline → Edit → Variables)
2. Find variable: `DB_PASSWORD`
3. Change value from `devpass` or `password` to: **`devpass123`**
4. Save

Without this, future pipeline runs will fail with "password authentication failed".

## Verification
After updating the pipeline variable, run the pipeline once to verify it succeeds.
