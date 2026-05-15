# Removed Files Notice

## Files Removed for Security Reasons

The following files were removed from version control on 2026-05-15 due to containing sensitive credentials:

### `infra/docker/env.txt`
- **Reason for removal**: Contained AWS Access Key ID and Secret Access Key
- **Original purpose**: Environment configuration file for Docker containers
- **Impact**: Application requires this file to connect to AWS services (Bedrock, RDS, Cognito, etc.)
- **Location**: `infra/docker/env.txt`

## For Future Portfolio/Cleanup Work

If you attempt to run this application in the future, you will need to:

1. Recreate `infra/docker/env.txt` with valid AWS credentials and configuration
2. The file should contain environment variables for:
   - AWS credentials (Access Key ID, Secret Access Key, Region)
   - Database connection strings
   - Cognito user pool configuration
   - Bedrock model IDs
   - Other service endpoints

3. Alternatively, migrate to a more secure credential management approach:
   - Use AWS IAM roles instead of hardcoded credentials
   - Use AWS Secrets Manager or Parameter Store
   - Use environment variables injected at runtime
   - Use `.env` files that are properly gitignored

## Template Location

You can reference `infra/docker/.env.example` or similar example files in the repository to understand what variables are needed.

---

**Note**: This file was added when migrating from Azure DevOps to GitHub to document the removal of credential files from version control.
