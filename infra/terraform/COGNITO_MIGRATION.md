# Cognito Migration to Shared Configuration

## What Changed

**Old Setup (cognito.tf):**
- Cognito resources named with environment-specific references
- Would cause conflicts when deploying production
- Resource names: `aws_cognito_user_pool.dev_user_pool`, etc.

**New Setup (cognito-shared.tf):**
- Single Cognito pool shared by DEV and PROD
- Resource names: `aws_cognito_user_pool.shared_user_pool`, etc.
- Callback URLs include both DEV and PROD domains
- Same users can authenticate to either environment

## Migration Steps

### If DEV is Already Deployed

You need to import existing Cognito resources into the new resource names:

```bash
cd infra/terraform

# Remove old Cognito resources from state (doesn't delete them in AWS)
terraform state rm aws_cognito_user_pool.dev_user_pool
terraform state rm aws_cognito_user_pool_client.dev_chat_ui_client
terraform state rm aws_cognito_user_pool_domain.main
terraform state rm aws_cognito_user_group.admins
terraform state rm aws_cognito_user_group.users
terraform state rm aws_cognito_user.sysadmin
terraform state rm aws_cognito_user.testuser
terraform state rm aws_cognito_user_in_group.sysadmin_to_admins
terraform state rm aws_cognito_user_in_group.testuser_to_users

# Import into new resource names
terraform import aws_cognito_user_pool.shared_user_pool <USER_POOL_ID>
terraform import aws_cognito_user_pool_client.shared_chat_ui_client <USER_POOL_ID>/<CLIENT_ID>
terraform import aws_cognito_user_pool_domain.main us-east-1xbinef5ou
# ... repeat for other resources
```

**Get IDs from AWS Console or existing state:**
```bash
# Before removing from state, save the IDs
terraform state show aws_cognito_user_pool.dev_user_pool | grep "id "
terraform state show aws_cognito_user_pool_client.dev_chat_ui_client | grep "id "
```

### If Starting Fresh

No migration needed. Terraform will create the shared resources on first apply.

## Updated Callback URLs

The Cognito client now includes callback URLs for:
- `http://localhost:3000` (local development)
- `https://medai.selucapstone.com` (DEV environment)
- `https://medai-prod.selucapstone.com` (PROD environment)

## Impact

**Positive:**
- ✅ Single user base across environments (easier testing)
- ✅ No Cognito resource duplication (simpler management)
- ✅ Same test users work in both DEV and PROD
- ✅ Lower cost (only one Cognito pool)

**Considerations:**
- ⚠️ Users are shared - deleting a user affects both environments
- ⚠️ Authentication settings (password policy, MFA) affect both environments
- ⚠️ Production users will see the same user pool as DEV users

## Files Changed

- `cognito.tf` → `cognito.tf.old` (backup, can delete after successful migration)
- `cognito-shared.tf` (new)
- `outputs.tf` (updated references)
- `ecs.tf` (updated Cognito references in orchestrator environment variables)

## Rollback

If you need to rollback:

```bash
# Restore old file
mv cognito.tf.old cognito.tf
rm cognito-shared.tf

# Revert outputs.tf and ecs.tf changes
git checkout outputs.tf ecs.tf

# Re-import with old resource names if needed
```
