# Authentication Quick Reference

Quick reference for integrating with the authentication system in the chat-ui.

For full architecture details, see [Authentication Architecture](../concepts/authentication.md).  
For backend implementation details, see [`llm-orchestrator/src/auth.py`](../../llm-orchestrator/src/auth.py).

## Core Concepts

**Token type:** Cognito **access tokens** only. The orchestrator explicitly rejects ID tokens.  
**Identity flow:** `sub → user_identities → internal user_id`. Email is not involved at the API boundary.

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

### Login / Logout

```typescript
// src/App.tsx
import { signIn, signOut, getCurrentUser } from 'aws-amplify/auth';

const handleLogin = async (e: React.FormEvent) => {
  e.preventDefault();
  setLoginError(null);

  try {
    const { isSignedIn } = await signIn({
      username: username.trim(),
      password: password.trim()
    });

    if (isSignedIn) {
      await getCurrentUser(); // confirms session is active; return value not needed here
      setIsLoggedIn(true);
    }
  } catch (error) {
    setLoginError('Invalid username or password');
  }
};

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
```

### Send Access Token with API Requests

Use `fetchAuthSession` to retrieve the **access token** (not the ID token):

```typescript
// src/services/orchestrator.ts
import { fetchAuthSession } from 'aws-amplify/auth';

export async function getAccessToken(): Promise<string> {
  const session = await fetchAuthSession();
  const token = session.tokens?.accessToken?.toString();
  if (!token) throw new Error('No access token available');
  return token;
}

export async function sendQuery(query: string, conversationId?: string) {
  const token = await getAccessToken();

  const response = await fetch('/api/query', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify({ query, conversation_id: conversationId })
  });

  return response.json();
}
```

## Testing Authentication

### Test Users

```text
Username: sysadmin
Password: <stored in team password manager>
Group: admins

Username: testuser
Password: <stored in team password manager>
Group: users
```

### Obtain a Token via CLI

```bash
# Returns AccessToken, IdToken, RefreshToken
# Use AccessToken for API requests
TOKEN=$(aws cognito-idp admin-initiate-auth \
  --user-pool-id us-east-1_XBinEf5oU \
  --client-id 7g0gh4hagq65jmsd4pc3ka7bu6 \
  --auth-flow ADMIN_NO_SRP_AUTH \
  --auth-parameters USERNAME=sysadmin,PASSWORD='<your-password>' \
  --query 'AuthenticationResult.AccessToken' --output text)

# Test a protected endpoint
curl -X POST http://localhost:8080/api/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "Show me patient summaries"}'
```

## Common Issues

### "Invalid or expired token" (401)

Verify you are passing `accessToken`, not `idToken`. The orchestrator rejects ID tokens.

### Token expired

Access tokens expire after 60 minutes. Call `fetchAuthSession()` before each request — Amplify refreshes automatically when needed.

### "Public key not found"

JWKS cache issue in the orchestrator. Restart the container to clear.

## Resources

- [Full Architecture Guide](../concepts/authentication.md)
- [Authentication Setup](../AUTHENTICATION_SETUP.md)
- [Cognito Terraform Config](../../infra/terraform/cognito.tf)
- [User Database Schema](../../infra/docker/init/03-schema-users.sql)
- [AWS Amplify Docs](https://docs.amplify.aws/react/build-a-backend/auth/)
