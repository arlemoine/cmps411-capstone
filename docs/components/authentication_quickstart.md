# Authentication Quick Reference

Quick reference for implementing authentication in the llm-orchestrator and chat-ui.

For full architecture details, see [Authentication Architecture](../concepts/authentication.md).

## Core Concepts

**Key Rule:** Never use Cognito `sub` as your primary key. Always map it to your internal user ID.

**Flow:**
1. User logs in with email/password
2. Cognito returns JWT with `sub`
3. Look up `sub` in `user_identities` table
4. Get your internal `user_id`
5. Use `user_id` for all app operations

## Cognito Configuration

From Terraform outputs:

```bash
cd infra/terraform
terraform output cognito_user_pool_id  # us-east-1_XBinEf5oU
terraform output cognito_client_id      # 7g0gh4hagq65jmsd4pc3ka7bu6
```

Region: `us-east-1`

## Frontend (chat-ui) Implementation

### Install Dependencies

```bash
cd chat-ui
npm install aws-amplify @aws-amplify/ui-react
```

### Configure Amplify

```typescript
// src/config/amplify.ts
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

### Replace Mock Login

```typescript
// src/App.tsx
import { signIn, signOut, getCurrentUser } from 'aws-amplify/auth';

// Replace the mock handleLogin function (lines 85-99)
const handleLogin = async (e: React.FormEvent) => {
  e.preventDefault();
  setLoginError(null);
  
  try {
    // Authenticate with Cognito
    const { isSignedIn } = await signIn({
      username: username.trim(),
      password: password.trim()
    });
    
    if (isSignedIn) {
      // Get user session
      const user = await getCurrentUser();
      setIsLoggedIn(true);
      
      // Optional: Send to backend to create/update user mapping
      await fetch('/api/auth/login', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${await getIdToken()}`
        }
      });
    }
  } catch (error) {
    setLoginError('Invalid username or password');
  }
};

// Replace handleLogout (lines 101-113)
const handleLogout = async () => {
  try {
    await signOut();
    setIsLoggedIn(false);
    setMessages([]);
    setConversationId(undefined);
  } catch (error) {
    console.error('Logout error:', error);
  }
};

// Helper to get ID token for API calls
async function getIdToken() {
  const session = await fetchAuthSession();
  return session.tokens?.idToken?.toString();
}
```

### Send Token with API Requests

```typescript
// src/services/orchestrator.ts
import { fetchAuthSession } from 'aws-amplify/auth';

export async function sendQuery(query: string, conversationId?: string) {
  // Get ID token from Cognito session
  const session = await fetchAuthSession();
  const idToken = session.tokens?.idToken?.toString();
  
  const response = await fetch('/api/query', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${idToken}`  // ← Include token
    },
    body: JSON.stringify({ query, conversation_id: conversationId })
  });
  
  return response.json();
}
```

## Backend (llm-orchestrator) Implementation

### Install Dependencies

```bash
cd llm-orchestrator
pip install python-jose[cryptography] requests
```

### JWT Verification Middleware

```python
# app/auth.py
from jose import jwt, JWTError
from fastapi import HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthCredentials
import requests
from functools import lru_cache

security = HTTPBearer()

# Cognito configuration
COGNITO_REGION = "us-east-1"
COGNITO_USER_POOL_ID = "us-east-1_XBinEf5oU"
COGNITO_APP_CLIENT_ID = "7g0gh4hagq65jmsd4pc3ka7bu6"

# JWKS endpoint for public keys
JWKS_URL = f"https://cognito-idp.{COGNITO_REGION}.amazonaws.com/{COGNITO_USER_POOL_ID}/.well-known/jwks.json"

@lru_cache()
def get_jwks():
    """Fetch Cognito public keys (cached)."""
    response = requests.get(JWKS_URL)
    return response.json()

def verify_token(token: str) -> dict:
    """
    Verify JWT token from Cognito and return decoded claims.
    """
    try:
        # Get public keys
        jwks = get_jwks()
        
        # Decode header to get key ID
        unverified_header = jwt.get_unverified_header(token)
        
        # Find matching public key
        rsa_key = None
        for key in jwks["keys"]:
            if key["kid"] == unverified_header["kid"]:
                rsa_key = {
                    "kty": key["kty"],
                    "kid": key["kid"],
                    "use": key["use"],
                    "n": key["n"],
                    "e": key["e"]
                }
                break
        
        if not rsa_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Public key not found"
            )
        
        # Verify and decode token
        payload = jwt.decode(
            token,
            rsa_key,
            algorithms=["RS256"],
            audience=COGNITO_APP_CLIENT_ID,
            issuer=f"https://cognito-idp.{COGNITO_REGION}.amazonaws.com/{COGNITO_USER_POOL_ID}"
        )
        
        return payload
        
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}"
        )

async def get_current_user(credentials: HTTPAuthCredentials = Depends(security)) -> str:
    """
    Dependency to get current user ID from JWT token.
    Returns YOUR internal user_id (not Cognito sub).
    """
    token = credentials.credentials
    
    # Verify token and get Cognito sub
    claims = verify_token(token)
    cognito_sub = claims["sub"]
    email = claims.get("email")
    
    # Look up internal user ID
    from app.database import get_user_id_from_cognito_sub
    user_id = get_user_id_from_cognito_sub(cognito_sub, email)
    
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return user_id
```

### Database Helper Functions

```python
# app/database.py
import psycopg2
from uuid import uuid4

def get_user_id_from_cognito_sub(cognito_sub: str, email: str) -> str:
    """
    Look up internal user ID from Cognito sub.
    Creates user and identity mapping if not found (handles Cognito resets).
    Uses the user_data database.
    """
    conn = get_db_connection('user_data')
    cursor = conn.cursor()
    
    # Try to find existing identity mapping
    cursor.execute("""
        SELECT user_id 
        FROM user_identities 
        WHERE provider = 'cognito' 
        AND provider_user_id = %s
    """, (cognito_sub,))
    
    result = cursor.fetchone()
    if result:
        return result[0]
    
    # No mapping found - check if user exists by email
    cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
    user_result = cursor.fetchone()
    
    if user_result:
        # User exists but mapping is missing (Cognito was reset)
        user_id = user_result[0]
        cursor.execute("""
            INSERT INTO user_identities (user_id, provider, provider_user_id)
            VALUES (%s, 'cognito', %s)
        """, (user_id, cognito_sub))
        conn.commit()
        return user_id
    
    # Brand new user - create user and mapping
    user_id = str(uuid4())
    cursor.execute("""
        INSERT INTO users (id, email)
        VALUES (%s, %s)
    """, (user_id, email))
    
    cursor.execute("""
        INSERT INTO user_identities (user_id, provider, provider_user_id)
        VALUES (%s, 'cognito', %s)
    """, (user_id, cognito_sub))
    
    conn.commit()
    return user_id

def get_db_connection(database: str = 'user_data'):
    """
    Get connection to specified database.
    Defaults to user_data database for authentication operations.
    """
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "database"),
        port=os.getenv("DB_PORT", "5432"),
        database=database,
        user=os.getenv("DB_USER", "dev"),
        password=os.getenv("DB_PASSWORD", "devpass")
    )
```

### Protected Route Example

```python
# app/main.py
from fastapi import FastAPI, Depends
from app.auth import get_current_user

app = FastAPI()

@app.post("/api/query")
async def query(
    request: QueryRequest,
    user_id: str = Depends(get_current_user)  # ← Requires auth
):
    """
    Protected endpoint - requires valid JWT token.
    user_id is YOUR internal user ID (not Cognito sub).
    """
    # Save to database using user_id
    save_conversation(user_id, request.conversation_id, request.query)
    
    # Process query...
    response = await process_query(request.query)
    
    return {"response": response, "user_id": user_id}
```

## Testing Authentication

### Test Users

Created in Cognito via Terraform:

```
Username: sysadmin
Password: TestPass123!
Group: admins

Username: testuser  
Password: TestPass123!
Group: users
```

### Manual Testing

```bash
# Test authentication via CLI
aws cognito-idp admin-initiate-auth \
  --user-pool-id us-east-1_XBinEf5oU \
  --client-id 7g0gh4hagq65jmsd4pc3ka7bu6 \
  --auth-flow ADMIN_NO_SRP_AUTH \
  --auth-parameters USERNAME=sysadmin,PASSWORD='TestPass123!'

# This returns tokens - use IdToken for API requests
```

### Test with curl

```bash
# Get token from login response
TOKEN="eyJraWQ..."

# Test protected endpoint
curl -X POST http://localhost:8080/api/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "Show me patient summaries"}'
```

## Common Issues

**Issue:** "Public key not found" error

**Fix:** JWKS cache may be stale. Restart orchestrator or clear cache.

**Issue:** User not found after login

**Fix:** Check that `user_identities` table has mapping for Cognito sub. Run the lazy migration logic in `get_user_id_from_cognito_sub()`.

**Issue:** Token expired

**Fix:** Tokens expire after 60 minutes. Frontend should refresh using refresh token.

## Disaster Recovery

If Cognito user pool must be recreated:

**Option 1:** Lazy migration (automatic) - Users are recreated as they log in

**Option 2:** Bulk migration script - See `docs/concepts/authentication.md` for script

Both approaches preserve all user data (chat history, bookmarks, preferences).

## Next Steps

1. Implement frontend login with Amplify
2. Add JWT verification middleware to orchestrator
3. Update API endpoints to use `get_current_user` dependency
4. Test with sysadmin and testuser accounts
5. Add conversation storage to `healthcare_users` database

## Resources

- [Full Architecture Guide](../concepts/authentication.md)
- [Cognito Terraform Config](../../infra/terraform/cognito.tf)
- [User Database Schema](../../infra/docker/init/03-schema-users.sql)
- [AWS Amplify Docs](https://docs.amplify.aws/react/build-a-backend/auth/)
