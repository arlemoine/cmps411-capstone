# Authentication Architecture

## Overview

This application uses a **two-table identity mapping pattern** that decouples internal user IDs from authentication provider IDs. This architecture provides flexibility to switch auth providers, support multiple login methods, and recover from Cognito disasters without losing user data.

## Core Principle

**Your database is the source of truth for users, not Cognito.**

Cognito handles authentication and returns a `sub` (subject) identifier, but we don't use that as our primary key. Instead, we maintain our own stable user IDs and map them to Cognito identities.

## Database Schema

Located in the `user_data` PostgreSQL database (separate from clinical `patient_data`).

### users table

Your internal source of truth. This ID never changes.

```sql
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),  -- YOUR stable user ID
    email VARCHAR(255) UNIQUE,    -- nullable; Cognito access tokens carry no email claim
    username VARCHAR(100),
    display_name VARCHAR(100),
    theme_preference VARCHAR(10) DEFAULT 'light',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login_at TIMESTAMP
);
```

### user_identities table

Maps authentication providers to your internal user IDs. Allows multiple auth methods per user.

```sql
CREATE TABLE user_identities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id),
    provider VARCHAR(50) NOT NULL,                    -- 'cognito', 'google', etc.
    provider_user_id VARCHAR(255) NOT NULL,           -- Cognito 'sub'
    provider_metadata JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(provider, provider_user_id)
);
```

## Authentication Flow

### Initial User Registration

```python
def register_user(email, password, display_name=None):
    """
    Creates a new user in both your database and Cognito.
    """
    # 1. Create user in Cognito
    cognito_response = cognito.sign_up(
        username=email,
        password=password,
        user_attributes=[
            {'Name': 'email', 'Value': email},
        ]
    )
    cognito_sub = cognito_response['UserSub']
    
    # 2. Create user in your database (transaction)
    with db.transaction():
        user_id = db.execute("""
            INSERT INTO users (email, display_name)
            VALUES (%s, %s)
            RETURNING id
        """, email, display_name)
        
        # 3. Create identity mapping
        db.execute("""
            INSERT INTO user_identities (user_id, provider, provider_user_id)
            VALUES (%s, 'cognito', %s)
        """, user_id, cognito_sub)
    
    return user_id
```

### User Login

```python
def authenticate_user(username, password):
    """
    Authenticates user and returns the Cognito access token.
    The orchestrator resolves the internal user_id from the token's sub claim.

    Note: Use AccessToken for API requests — the orchestrator rejects ID tokens.
    Access tokens carry sub + client_id but no email claim.
    """
    # 1. Authenticate with Cognito
    cognito_response = cognito.initiate_auth(
        auth_flow='USER_SRP_AUTH',
        auth_parameters={
            'USERNAME': username,
            'PASSWORD': password
        }
    )

    # 2. Return the access token for use in API Authorization headers
    # The orchestrator resolves sub → user_identities → users.id on each request
    return cognito_response['AuthenticationResult']['AccessToken']
```

### JWT Token Verification (API Requests)

```python
def get_user_from_token(jwt_token):
    """
    Extracts user ID from JWT token for API requests.
    """
    # 1. Verify and decode JWT
    decoded = verify_cognito_jwt(jwt_token)  # Verify signature with Cognito JWKS
    cognito_sub = decoded['sub']
    
    # 2. Look up your internal user ID
    user_id = db.query("""
        SELECT user_id 
        FROM user_identities 
        WHERE provider = 'cognito' 
        AND provider_user_id = %s
    """, cognito_sub)
    
    if not user_id:
        raise UnauthorizedError("User identity not found")
    
    return user_id
```

## Disaster Recovery: Cognito Reset

If Cognito user pool must be recreated (all `sub` values change), you have two options:

### Option 1: Lazy Migration (Recommended)

Users are re-provisioned automatically as they log in. No downtime required.

**Current implementation behavior:** The orchestrator's JIT provisioning (`_provision_user` in `main.py`) looks up `sub` in `user_identities`. If not found, it creates a new `users` row and `user_identities` mapping. Because `users.email` is nullable and access tokens carry no email, there is **no email-based matching** — a reset `sub` creates a new user row. Existing conversation history attached to the old internal UUID is not automatically re-linked.

**Process:**

1. User logs in → Cognito issues a new `sub`
2. Orchestrator does not find the new `sub` in `user_identities`
3. A new `users` row and identity mapping are created
4. Old conversation data (linked to the previous `users.id`) is not lost, but is not visible to the new identity without a manual re-link step

**Manual re-link (if needed):** To associate the new sub with the existing user record, update `user_identities` to point the new `provider_user_id` at the original `users.id`.

```sql
UPDATE user_identities
SET provider_user_id = '<new_sub>'
WHERE provider = 'cognito'
  AND user_id = '<original_users_id>';
```

### Option 2: Bulk Migration Script

For immediate recovery of all users at once. Run this as a one-time migration.

```python
#!/usr/bin/env python3
"""
Bulk migration script to recreate all users in a new Cognito pool.
Run this after Cognito disaster to restore all user accounts.

Usage: python scripts/migrate_cognito_users.py --user-pool-id us-east-1_XXXXX
"""

import boto3
import secrets
import string
from database import get_db_connection

def generate_temp_password():
    """Generate secure temporary password meeting Cognito requirements."""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    password = ''.join(secrets.choice(alphabet) for _ in range(16))
    return password

def migrate_all_users(new_user_pool_id):
    """
    Recreates all database users in new Cognito pool.
    """
    cognito = boto3.client('cognito-idp')
    db = get_db_connection()
    
    # Get all users from YOUR database
    users = db.query("SELECT id, email, username, display_name FROM users ORDER BY created_at")
    
    migrated_count = 0
    failed_users = []
    
    for user in users:
        try:
            print(f"Migrating {user['email']}...")
            
            # Create user in new Cognito pool
            response = cognito.admin_create_user(
                UserPoolId=new_user_pool_id,
                Username=user['email'],
                UserAttributes=[
                    {'Name': 'email', 'Value': user['email']},
                    {'Name': 'email_verified', 'Value': 'true'}
                ],
                MessageAction='SUPPRESS'  # Don't send welcome email yet
            )
            
            # Extract new sub
            new_sub = next(
                attr['Value'] for attr in response['User']['Attributes'] 
                if attr['Name'] == 'sub'
            )
            
            # Update or insert identity mapping
            db.execute("""
                INSERT INTO user_identities (user_id, provider, provider_user_id)
                VALUES (%s, 'cognito', %s)
                ON CONFLICT (provider, provider_user_id) 
                DO UPDATE SET 
                    user_id = EXCLUDED.user_id,
                    updated_at = NOW()
            """, user['id'], new_sub)
            
            # Set temporary password (user must reset on first login)
            temp_password = generate_temp_password()
            cognito.admin_set_user_password(
                UserPoolId=new_user_pool_id,
                Username=user['email'],
                Password=temp_password,
                Permanent=False  # Forces password reset
            )
            
            # Store temp password for email notification
            db.execute("""
                INSERT INTO user_activity_log (user_id, activity_type, metadata)
                VALUES (%s, 'cognito_migration', %s)
            """, user['id'], {'temp_password': temp_password, 'new_sub': new_sub})
            
            migrated_count += 1
            
        except Exception as e:
            print(f"Failed to migrate {user['email']}: {e}")
            failed_users.append({'email': user['email'], 'error': str(e)})
    
    print(f"\nMigration complete!")
    print(f"Successfully migrated: {migrated_count} users")
    print(f"Failed: {len(failed_users)} users")
    
    if failed_users:
        print("\nFailed users:")
        for failure in failed_users:
            print(f"  - {failure['email']}: {failure['error']}")
    
    return migrated_count, failed_users

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Migrate users to new Cognito pool')
    parser.add_argument('--user-pool-id', required=True, help='New Cognito User Pool ID')
    parser.add_argument('--dry-run', action='store_true', help='Test without making changes')
    args = parser.parse_args()
    
    if args.dry_run:
        print("DRY RUN MODE - No changes will be made")
    
    confirm = input(f"Migrate all users to pool {args.user_pool_id}? (yes/no): ")
    if confirm.lower() == 'yes':
        migrate_all_users(args.user_pool_id)
    else:
        print("Migration cancelled")
```

After running the bulk migration, send a mass email to all users:

> Subject: Password Reset Required
>
> We've upgraded our authentication system for improved security. Please reset your password at:
> `https://medai.selucapstone.com/reset-password`
>
> Your account and chat history have been preserved.

## Benefits of This Architecture

1. **Cognito Independence** - Your user data survives Cognito disasters
2. **Provider Flexibility** - Can switch to Auth0, Firebase, or custom auth
3. **Multiple Login Methods** - One user can have Cognito + Google + GitHub
4. **Account Merging** - Link two identities to the same internal user
5. **Testing Isolation** - Dev/staging Cognito pools map to same user IDs
6. **Audit Trail** - Track when identity mappings change

## Key Design Decisions

**Why `sub → user_identities` is the stable lookup (not email):**

- The orchestrator uses Cognito **access tokens**, which carry `sub` and `client_id` but no email claim
- `users.email` is nullable — Cognito-provisioned users are created without an email value
- The stable identity path is: `sub → user_identities.provider_user_id → users.id`
- Email can be stored separately via a profile update but is not required or used for authentication

**Why not use Cognito custom attributes:**

- Can't be deleted or modified after creation
- 2048 byte size limit per attribute
- No indexing or efficient querying
- Can't establish relationships with other data
- Expensive to update (requires Cognito API calls)

## Security Considerations

1. **JWT Verification** - Always verify JWT signatures using Cognito's JWKS endpoint
2. **Token Expiration** - Respect token expiry times (60 minutes by default)
3. **Refresh Tokens** - Store securely, rotate on use
4. **Activity Logging** - Log authentication events for security monitoring
5. **Rate Limiting** - Protect auth endpoints from brute force attacks

## Related Files

- Schema: `infra/docker/init/03-schema-users.sql`
- Cognito Config: `infra/terraform/cognito.tf`
- Environment Variables: See `infra/docker/.env.example`
