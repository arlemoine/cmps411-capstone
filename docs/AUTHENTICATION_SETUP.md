# Authentication Setup Summary

Complete overview of the authentication system for the Healthcare AI application.

## Quick Links

- [Authentication Architecture](concepts/authentication.md) - Full design rationale and disaster recovery
- [Quick Start Guide](components/authentication_quickstart.md) - Code examples for developers
- [Infrastructure Guide](components/infra.md) - Cognito management and setup

## System Overview

**Authentication Provider:** AWS Cognito
**User Database:** PostgreSQL (`user_data` database)
**Architecture Pattern:** Two-table identity mapping

### Why This Architecture?

Your database is the source of truth, not Cognito. This protects user data from:
- Cognito pool resets (all `sub` values change)
- Provider switching (Cognito → Auth0, etc.)
- Multiple login methods (email + Google + GitHub)
- Testing/staging environments with different Cognito pools

Email is the stable identifier that links everything together.

## Database Schema

Two key tables in `user_data` database:

```sql
-- Your internal users (stable IDs)
users (
    id UUID PRIMARY KEY,           -- YOUR stable user ID
    email VARCHAR(255) UNIQUE,     -- Stable identifier
    display_name, theme_preference, etc.
)

-- Maps auth providers to your users
user_identities (
    user_id UUID → users(id),
    provider VARCHAR(50),           -- 'cognito', 'google', etc.
    provider_user_id VARCHAR(255)   -- Cognito 'sub'
)
```

Schema file: `infra/docker/init/03-schema-users.sql`

## Cognito Configuration

Created via Terraform (`infra/terraform/cognito.tf`):

```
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

```
Username: sysadmin
Password: <stored in team password manager>
Group: admins

Username: testuser
Password: <stored in team password manager>
Group: users
```

## Implementation Checklist

### Frontend (chat-ui)

- [ ] Install: `npm install aws-amplify @aws-amplify/ui-react`
- [ ] Configure Amplify with Cognito credentials
- [ ] Replace mock login (lines 85-99) with Cognito `signIn()`
- [ ] Replace mock logout (lines 101-113) with Cognito `signOut()`
- [ ] Add Authorization header to API calls with JWT token
- [ ] Test with sysadmin/testuser accounts

Code examples: `docs/components/authentication_quickstart.md`

### Backend (llm-orchestrator)

- [ ] Install: `pip install python-jose[cryptography] requests`
- [ ] Create JWT verification middleware (`app/auth.py`)
- [ ] Create database helper to map Cognito sub → user_id
- [ ] Add `get_current_user` dependency to protected routes
- [ ] Update database connections to use `healthcare_users` DB
- [ ] Add user activity logging
- [ ] Test token verification with test users

Code examples: `docs/components/authentication_quickstart.md`

### Database

- [ ] Run `docker compose down -v` to reset
- [ ] Run `docker compose up` to create both databases
- [ ] Verify `patient_data` database exists (clinical data)
- [ ] Verify `user_data` database exists (application users)
- [ ] Verify tables created in `user_data`: `users`, `user_identities`, `conversations`, `messages`, `bookmarks`

Schemas:
- `infra/docker/init/00-create-databases.sql` - Creates both databases
- `infra/docker/init/01-schema-patients.sql` - Patient data schema
- `infra/docker/init/03-schema-users.sql` - User data schema

## Authentication Flow

```
┌─────────────┐
│   User      │
│  (Browser)  │
└──────┬──────┘
       │ 1. Login (email/password)
       ▼
┌─────────────────┐
│   Cognito       │ 2. Verify credentials
│  (AWS Service)  │ 3. Return JWT (contains 'sub')
└────────┬────────┘
         │ 4. JWT token
         ▼
┌────────────────────┐
│   Orchestrator     │ 5. Verify JWT signature
│   (FastAPI)        │ 6. Extract 'sub' from token
└────────┬───────────┘
         │ 7. Query: SELECT user_id FROM user_identities 
         │            WHERE provider='cognito' AND provider_user_id='sub'
         ▼
┌────────────────────┐
│   Database         │ 8. Return internal user_id
│   (user_data)      │ 9. If not found: create user + mapping (lazy migration)
└────────┬───────────┘
         │ 10. Use user_id for all app operations
         ▼
┌────────────────────┐
│  Save to:          │
│  - conversations   │
│  - messages        │
│  - bookmarks       │
└────────────────────┘
```

## Disaster Recovery

If Cognito must be recreated (nuclear option):

### Option 1: Lazy Migration (Recommended)
- No action needed upfront
- Users are recreated as they log in
- Identity mappings update automatically
- See `authenticate_user_with_recovery()` in architecture docs

### Option 2: Bulk Migration
- Run migration script to recreate all users
- Updates all identity mappings
- Sends password reset emails
- See script in `docs/concepts/authentication.md`

**Key point:** All user data (chat history, bookmarks, preferences) is preserved because it references YOUR user IDs, not Cognito subs.

## Testing

### Test Login via CLI

```bash
aws cognito-idp admin-initiate-auth \
  --user-pool-id "$COGNITO_USER_POOL_ID" \
  --client-id "$COGNITO_CLIENT_ID" \
  --auth-flow ADMIN_NO_SRP_AUTH \
  --auth-parameters USERNAME=sysadmin,PASSWORD='<your-password>'
```

Returns access token, ID token, and refresh token.

### Test Protected Endpoint

```bash
# Extract IdToken from above response
TOKEN="eyJraWQ..."

curl -X POST http://localhost:8080/api/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "test"}'
```

Should return response (not 401 Unauthorized).

### Test Hosted UI

Visit: https://us-east-1xbinef5ou.auth.us-east-1.amazoncognito.com/login?client_id=7g0gh4hagq65jmsd4pc3ka7bu6&response_type=code&redirect_uri=http%3A%2F%2Flocalhost%3A3000

Login with sysadmin or testuser (credentials in team password manager)

Should redirect to `http://localhost:3000?code=xxxxx`

## Environment Variables

Add to `.env` (see `infra/docker/.env.example`):

```bash
# Cognito
COGNITO_REGION=us-east-1
COGNITO_USER_POOL_ID=us-east-1_XBinEf5oU
COGNITO_CLIENT_ID=7g0gh4hagq65jmsd4pc3ka7bu6

# User Database
USER_DB_URL=postgresql://dev:devpass@database:5432/user_data

# Patient Database (for MCP server)
DATABASE_URL=postgresql+asyncpg://dev:devpass@database:5432/patient_data
```

## Common Issues

**"User not found" after login**
→ Check `user_identities` table has mapping for Cognito sub
→ Lazy migration should create it automatically

**"Invalid token" error**
→ Verify JWKS URL is reachable
→ Check token hasn't expired (60 min default)
→ Restart orchestrator to clear JWKS cache

**"Public key not found"**
→ JWKS cache issue, restart orchestrator

**Users lose data after Cognito reset**
→ Run bulk migration script or rely on lazy migration
→ Verify email is preserved in `users` table

## Security Notes

1. **Never expose refresh tokens** - Store securely client-side
2. **Always verify JWT signatures** - Use Cognito JWKS endpoint
3. **Log authentication events** - Use `user_activity_log` table
4. **Rate limit login attempts** - Protect against brute force
5. **Use HTTPS in production** - Tokens are sensitive

## Related Files

```
infra/
├── terraform/
│   └── cognito.tf                    # Cognito infrastructure
└── docker/
    └── init/
        └── 03-schema-users.sql        # User database schema

docs/
├── concepts/
│   └── authentication.md             # Full architecture guide
└── components/
    ├── authentication_quickstart.md  # Code examples
    └── infra.md                      # Infrastructure management
```

## Next Steps

1. Review [Authentication Architecture](concepts/authentication.md)
2. Implement frontend with [Quick Start Guide](components/authentication_quickstart.md)
3. Implement backend JWT verification
4. Test with sysadmin and testuser accounts
5. Deploy to staging/production
6. Monitor `user_activity_log` for issues

## Questions?

See the Q&A sections in:
- [Infrastructure Docs](components/infra.md#qa)
- [Authentication Architecture](concepts/authentication.md)

Or check existing Cognito users:
```bash
aws cognito-idp list-users --user-pool-id us-east-1_XBinEf5oU
```
