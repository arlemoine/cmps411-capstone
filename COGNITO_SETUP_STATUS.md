# Cognito Setup Status

## Infrastructure Lead Tasks

### ✅ COMPLETE

**Cognito Configuration:**
- [x] User pool created with secure password policy
- [x] App client configured for OAuth flows
- [x] User groups created (admins, users)
- [x] Test users created (sysadmin, testuser)
- [x] Hosted UI domain configured
- [x] Callback URLs set (localhost + production)
- [x] Terraform outputs configured (user pool ID, client ID)

**Database Architecture:**
- [x] patient_data database created and configured
- [x] user_data database created with authentication schema
- [x] Identity mapping tables (users + user_identities)
- [x] Chat history tables (conversations + messages)
- [x] Docker Compose updated with correct database names
- [x] Terraform ECS tasks updated with database connections
- [x] MCP server verified working with patient_data ✓

**Documentation:**
- [x] Authentication architecture documented
- [x] Database setup guide created
- [x] Developer quickstart with code examples
- [x] RDS setup instructions
- [x] Validation checklist

### ⬜ REMAINING (One-Time Manual Step)

**Set Test User Passwords:**

After terraform apply creates Cognito, run once:

```bash
# Get user pool ID
cd infra/terraform
terraform output cognito_user_pool_id

# Set passwords for test users
aws cognito-idp admin-set-user-password \
  --user-pool-id us-east-1_XBinEf5oU \
  --username sysadmin \
  --password "YourSecurePassword123!" \
  --permanent

aws cognito-idp admin-set-user-password \
  --user-pool-id us-east-1_XBinEf5oU \
  --username testuser \
  --password "YourSecurePassword123!" \
  --permanent
```

**Note:** Already done if you ran these commands earlier.

## Frontend Team Tasks

### ⬜ TODO

**Install AWS Amplify:**
```bash
cd chat-ui
npm install aws-amplify @aws-amplify/ui-react
```

**Configure Amplify:**

Create `chat-ui/src/config/amplify.ts`:
```typescript
import { Amplify } from 'aws-amplify';

Amplify.configure({
  Auth: {
    Cognito: {
      userPoolId: 'us-east-1_XBinEf5oU',
      userPoolClientId: '7g0gh4hagq65jmsd4pc3ka7bu6',
      region: 'us-east-1'
    }
  }
});
```

**Replace Mock Login:**

In `chat-ui/src/App.tsx`:
- Replace localStorage mock auth (lines 85-99)
- Use Cognito `signIn()` function
- Replace handleLogout with Cognito `signOut()`

**Add Authorization Headers:**

In `chat-ui/src/services/orchestrator.ts`:
- Get JWT token from Amplify session
- Add `Authorization: Bearer <token>` to API requests

**Reference:** `docs/components/authentication_quickstart.md`

## Backend Team (Orchestrator) Tasks

### ⬜ TODO

**Install JWT Library:**
```bash
cd llm-orchestrator
pip install python-jose[cryptography] requests
```

**Add JWT Verification:**

Create `llm-orchestrator/src/auth.py`:
- Verify JWT signature using Cognito JWKS
- Extract `sub` from token
- Map `sub` to internal user_id via user_identities table

**Update API Endpoints:**

Add authentication dependency:
```python
from src.auth import get_current_user

@app.post("/api/query")
async def query(
    request: QueryRequest,
    user_id: str = Depends(get_current_user)  # Requires valid JWT
):
    # Use user_id to save chat history
    pass
```

**Connect to user_data Database:**

Environment variable already set:
- `USER_DB_URL` points to user_data database
- Use for user authentication and chat history queries

**Reference:** `docs/components/authentication_quickstart.md`

## MCP Server Team

### ✅ NO CHANGES NEEDED

MCP server:
- ✅ Connects to patient_data database correctly
- ✅ Queries working (verified with test)
- ✅ No authentication changes needed (secured via orchestrator)

## Validation Results

### ✅ All Tests Passed

```
Test 1: Databases exist
  patient_data ✓
  user_data ✓

Test 2: Patient tables (15 tables)
  patients, diagnoses, medications, etc. ✓

Test 3: Patient data (999 patients) ✓

Test 4: User tables (6 tables)
  users, user_identities, conversations, messages, bookmarks ✓

Test 5: MCP server health check ✓

Test 6: MCP can query patient data ✓
  Successfully retrieved patients by age
```

## User Database Status

### Current State

**Tables Created:**
- users (empty - will populate on first login)
- user_identities (empty - will populate on first login)
- conversations (empty)
- messages (empty)
- bookmarks (empty)
- user_activity_log (empty)

**Expected Behavior:**

When first user logs in:
1. Frontend authenticates with Cognito → Gets JWT with `sub`
2. Orchestrator receives JWT
3. Orchestrator verifies JWT and extracts `sub` + email
4. Orchestrator queries user_identities for `sub`
5. Not found → Creates new user + identity mapping
6. Returns internal user_id to application
7. Future logins use cached identity mapping

**Why Empty is OK:**

User records are created **on-demand** during first login (lazy initialization).
This is standard for authentication systems - you don't pre-populate users.

## What You Need From Developers

**Configuration Values:**

Provide to both frontend and backend teams:
```bash
COGNITO_REGION=us-east-1
COGNITO_USER_POOL_ID=us-east-1_XBinEf5oU
COGNITO_CLIENT_ID=7g0gh4hagq65jmsd4pc3ka7bu6
```

Get these anytime with:
```bash
cd infra/terraform
terraform output cognito_user_pool_id
terraform output cognito_client_id
```

**Test Credentials:**

For development testing:
```
Username: sysadmin
Password: <whatever you set>
Group: admins

Username: testuser
Password: <whatever you set>
Group: users
```

**Documentation:**

Point developers to:
- `docs/AUTHENTICATION_SETUP.md` - Overview
- `docs/components/authentication_quickstart.md` - Code examples
- `docs/concepts/authentication.md` - Architecture deep dive

## Timeline Estimate

**Frontend Integration:** 2-4 hours
- Replace mock auth with Amplify
- Add JWT to API requests
- Test login flow

**Backend Integration:** 3-5 hours
- JWT verification middleware
- User database connection
- Identity mapping queries
- Test protected endpoints

**Testing:** 1-2 hours
- End-to-end authentication flow
- Chat history persistence
- User preferences

**Total:** 1-2 days for complete integration

## Next Steps

1. **Merge this branch** to development
2. **Set Cognito passwords** (if not done)
3. **Assign to frontend/backend teams**
4. **Provide configuration values**
5. **Point to documentation**
6. **Schedule integration testing**

## Questions to Ask Developers

**Frontend:**
- "Do you have AWS Amplify experience?"
- "Need help with JWT token handling?"
- "Want to keep the existing login UI design?"

**Backend:**
- "Comfortable with JWT verification?"
- "Need help with database connection pooling?"
- "Want to use Alembic for future schema migrations?"

## Risk Assessment

**Low Risk Items:**
- ✅ Infrastructure is stable and tested
- ✅ Databases are working
- ✅ MCP server unaffected
- ✅ Documentation is comprehensive

**Medium Risk Items:**
- ⚠️ Frontend team new to AWS Amplify
- ⚠️ Backend team new to Cognito JWT verification
- ⚠️ First-time integration testing

**Mitigation:**
- Provide code examples (already in docs)
- Be available for questions
- Test incrementally (auth first, then chat history)

## Success Criteria

Authentication is complete when:
- [ ] User can log in via Cognito (not mock localStorage)
- [ ] JWT token is sent with API requests
- [ ] Orchestrator verifies JWT and extracts user_id
- [ ] Chat history is saved to user_data database
- [ ] User can see their past conversations after logout/login
- [ ] User preferences (theme) persist

## Reference Files

**Configuration:**
- `infra/terraform/cognito.tf` - Cognito setup
- `infra/docker/docker-compose.yml` - Database connections
- `infra/docker/init/03-schema-users.sql` - User tables

**Documentation:**
- `docs/AUTHENTICATION_SETUP.md` - Main guide
- `docs/components/authentication_quickstart.md` - Code examples
- `docs/concepts/authentication.md` - Architecture
- `docs/DATABASE_ARCHITECTURE.md` - Database design

**Validation:**
- `VALIDATION_SUMMARY.md` - Quick validation
- `infra/VALIDATION_CHECKLIST.md` - Comprehensive validation
