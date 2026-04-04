# Authentication Setup

Complete overview of the authentication system for the Healthcare AI application.

## Quick Links

- [Authentication Architecture](concepts/authentication.md) - Full design rationale
- [Quick Reference Guide](components/authentication_quickstart.md) - Frontend code examples
- [Infrastructure Guide](components/infra.md) - Cognito management and setup

## System Overview

**Authentication Provider:** AWS Cognito  
**User Database:** PostgreSQL (`user_data` database)  
**Architecture Pattern:** Two-table identity mapping (`user_identities` → `users`)

**Token type:** Cognito **access tokens** only. The orchestrator verifies the `token_use` claim and explicitly rejects ID tokens. Access tokens carry `sub` and `client_id` but no email claim.

## Identity Resolution

The identity path on every authenticated request:

```text
Cognito access token
  → verify JWT signature (RS256, Cognito JWKS)
  → extract sub claim
  → user_identities WHERE provider='cognito' AND provider_user_id=sub
  → users.id (internal UUID)
```

`users.email` is nullable — Cognito access tokens carry no email claim. Users are provisioned on first login via `sub` alone; email can be added via a separate profile update if needed.

## Database Schema

Two key tables in `user_data` database:

```sql
-- Internal users (stable IDs)
users (
    id UUID PRIMARY KEY,
    email VARCHAR(255) UNIQUE,   -- nullable; not required for Cognito users
    username, display_name, theme_preference, etc.
)

-- Maps auth providers to internal user IDs
user_identities (
    user_id UUID → users(id),
    provider VARCHAR(50),           -- 'cognito', 'google', etc.
    provider_user_id VARCHAR(255)   -- Cognito 'sub'
)
```

Schema file: `infra/docker/init/03-schema-users.sql`

## Cognito Configuration

Created via Terraform (`infra/terraform/cognito.tf`):

```text
User Pool ID: us-east-1_XBinEf5oU
Client ID: 7g0gh4hagq65jmsd4pc3ka7bu6
Region: us-east-1
Domain: us-east-1xbinef5ou

Callback URLs:
  - http://localhost:3000 (dev)
  - https://medai.selucapstone.com (prod)
```

Get current values:

```bash
cd infra/terraform
terraform output cognito_user_pool_id
terraform output cognito_client_id
```

### Test Users

```text
Username: sysadmin
Password: <stored in team password manager>
Group: admins

Username: testuser
Password: <stored in team password manager>
Group: users
```

## What Is Already Implemented

### Backend (llm-orchestrator)

- JWT verification middleware in `src/auth.py` — RS256, JWKS validation, `token_use` check
- `UserPrincipal(sub=...)` returned by `get_current_user` dependency
- JIT user provisioning: first login creates `users` row + `user_identities` mapping via `pg_advisory_xact_lock`
- All protected routes depend on `get_conversation_service` → `get_resolved_user_id` → `get_current_user`
- `USER_DB_URL` required at startup; server refuses to start without it

### Frontend (chat-ui)

See [Quick Reference Guide](components/authentication_quickstart.md) for Amplify setup and token acquisition code.

## Authentication Flow

```text
┌─────────────┐
│   User      │
│  (Browser)  │
└──────┬──────┘
       │ 1. Login (username/password)
       ▼
┌─────────────────┐
│   Cognito       │ 2. Verify credentials
│  (AWS Service)  │ 3. Return access token (contains 'sub')
└────────┬────────┘
         │ 4. Access token
         ▼
┌────────────────────┐
│   Orchestrator     │ 5. Verify JWT signature (RS256 + JWKS)
│   (FastAPI)        │ 6. Extract 'sub' from token
└────────┬───────────┘
         │ 7. SELECT user_id FROM user_identities
         │    WHERE provider='cognito' AND provider_user_id=sub
         ▼
┌────────────────────┐
│   Database         │ 8. Return internal user_id
│   (user_data)      │ 9. If not found: JIT-provision user + mapping
└────────┬───────────┘
         │ 10. Use user_id for all app operations
         ▼
┌────────────────────┐
│  Scoped to:        │
│  - conversations   │
│  - messages        │
└────────────────────┘
```

## Disaster Recovery

If Cognito must be recreated (all `sub` values change):

**Lazy migration (recommended):** No action needed upfront. Users log in, their new `sub` is not found in `user_identities`, and a new mapping is created automatically. Their existing data (conversations, messages) is preserved because it references the internal `users.id`, not the Cognito `sub`.

**Note:** Because `users.email` is nullable for Cognito users, the lazy migration does not attempt email-based matching. Each new login for an existing user will simply create a new `users` row unless a manual re-linking step is performed.

## Testing

### Obtain an Access Token via CLI

```bash
aws cognito-idp admin-initiate-auth \
  --user-pool-id "$COGNITO_USER_POOL_ID" \
  --client-id "$COGNITO_CLIENT_ID" \
  --auth-flow ADMIN_NO_SRP_AUTH \
  --auth-parameters USERNAME=sysadmin,PASSWORD='<your-password>'
```

Returns `AuthenticationResult` with `AccessToken`, `IdToken`, and `RefreshToken`.

### Test a Protected Endpoint

```bash
# Use AccessToken (not IdToken — the orchestrator rejects ID tokens)
TOKEN=$(aws cognito-idp admin-initiate-auth \
  --user-pool-id "$COGNITO_USER_POOL_ID" \
  --client-id "$COGNITO_CLIENT_ID" \
  --auth-flow ADMIN_NO_SRP_AUTH \
  --auth-parameters USERNAME=sysadmin,PASSWORD='<your-password>' \
  --query 'AuthenticationResult.AccessToken' --output text)

curl -X POST http://localhost:8080/api/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "test"}'
```

Should return a 200 response (not 401).

### Test Hosted UI

Visit: `https://us-east-1xbinef5ou.auth.us-east-1.amazoncognito.com/login?client_id=7g0gh4hagq65jmsd4pc3ka7bu6&response_type=code&redirect_uri=http%3A%2F%2Flocalhost%3A3000`

Login with sysadmin or testuser (credentials in team password manager).

Should redirect to `http://localhost:3000?code=xxxxx`.

## Environment Variables

Add to `.env` (see `infra/docker/.env.example`):

```bash
# Cognito
COGNITO_REGION=us-east-1
COGNITO_USER_POOL_ID=us-east-1_XBinEf5oU
COGNITO_CLIENT_ID=7g0gh4hagq65jmsd4pc3ka7bu6

# User Database
USER_DB_URL=postgresql://dev:devpass@database:5432/user_data
```

All three Cognito variables are required — the server will refuse to start if any are missing.

## Common Issues

**"Invalid or expired token"**
→ Verify you are using the `AccessToken`, not the `IdToken`
→ Check token hasn't expired (60 min default); obtain a fresh one

**"Public key not found" / JWKS error**
→ JWKS cache issue; restart the orchestrator container

**"Authentication service unavailable" (503)**
→ Orchestrator cannot reach the Cognito JWKS endpoint; check network/DNS

## Security Notes

1. Never expose refresh tokens — store securely client-side
2. Always verify JWT signatures — orchestrator uses Cognito JWKS endpoint
3. Access tokens expire after 60 minutes — frontend must refresh before expiry
4. Use HTTPS in production — tokens are sensitive

## Related Files

```text
infra/
├── terraform/
│   └── cognito.tf                    # Cognito infrastructure
└── docker/
    └── init/
        └── 03-schema-users.sql        # User database schema

llm-orchestrator/src/
├── auth.py                           # JWT verification, UserPrincipal
└── main.py                           # _provision_user, dependency chain

docs/
├── concepts/
│   └── authentication.md             # Full architecture guide
└── components/
    ├── authentication_quickstart.md  # Frontend code examples
    └── infra.md                      # Infrastructure management
```
