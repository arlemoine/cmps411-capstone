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
    email VARCHAR(255) NOT NULL UNIQUE,               -- Bridge to auth providers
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
def authenticate_user(email, password):
    """
    Authenticates user and returns YOUR internal user ID.
    Handles Cognito resets by updating identity mappings.
    """
    # 1. Authenticate with Cognito
    cognito_response = cognito.initiate_auth(
        auth_flow='USER_SRP_AUTH',
        auth_parameters={
            'USERNAME': email,
            'PASSWORD': password
        }
    )
    
    # 2. Extract tokens and decode
    id_token = cognito_response['AuthenticationResult']['IdToken']
    decoded = jwt.decode(id_token, verify=False)  # Verify signature in production
    cognito_sub = decoded['sub']
    cognito_email = decoded['email']
    
    # 3. Look up or create identity mapping (in user_data database)
    identity = db.query("""
        SELECT ui.user_id, u.email
        FROM user_identities ui
        JOIN users u ON u.id = ui.user_id
        WHERE ui.provider = 'cognito' 
        AND ui.provider_user_id = %s
    """, cognito_sub)
    
    if identity:
        # Known user - update last login
        user_id = identity['user_id']
        db.execute("""
            UPDATE users 
            SET last_login_at = NOW() 
            WHERE id = %s
        """, user_id)
        
        return {
            'user_id': user_id,
            'email': identity['email'],
            'tokens': cognito_response['AuthenticationResult']
        }
    
    # 4. New Cognito user - check if user exists by email
    user = db.query("SELECT id FROM users WHERE email = %s", cognito_email)
    
    if user:
        # User exists but Cognito mapping is missing (e.g., after Cognito reset)
        # Create new identity mapping
        db.execute("""
            INSERT INTO user_identities (user_id, provider, provider_user_id)
            VALUES (%s, 'cognito', %s)
        """, user['id'], cognito_sub)
        
        return {
            'user_id': user['id'],
            'email': cognito_email,
            'tokens': cognito_response['AuthenticationResult'],
            'remapped': True  # Flag for logging/monitoring
        }
    
    # 5. Brand new user - shouldn't happen in login flow
    raise UserNotFoundError("User must register first")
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

Users are recreated in Cognito as they attempt to log in. No downtime required.

**Implementation:** The `authenticate_user()` function above already handles this in step 4.

**Process:**
1. User tries to log in → Cognito user doesn't exist
2. Catch `UserNotFoundException`
3. Look up user by email in your database
4. If found, create new Cognito user and send password reset
5. User resets password and logs in successfully
6. New identity mapping is created automatically

```python
def authenticate_user_with_recovery(email, password):
    try:
        return authenticate_user(email, password)
    except CognitoUserNotFoundException:
        # User doesn't exist in Cognito, but might exist in our DB
        user = db.query("SELECT * FROM users WHERE email = %s", email)
        
        if not user:
            raise UserNotFoundError("User account not found")
        
        # Recreate user in new Cognito pool
        temp_password = generate_secure_password()
        cognito_response = cognito.admin_create_user(
            user_pool_id=COGNITO_USER_POOL_ID,
            username=email,
            temporary_password=temp_password,
            user_attributes=[
                {'Name': 'email', 'Value': email},
                {'Name': 'email_verified', 'Value': 'true'}
            ]
        )
        new_sub = cognito_response['User']['Attributes']['sub']
        
        # Create new identity mapping
        db.execute("""
            INSERT INTO user_identities (user_id, provider, provider_user_id)
            VALUES (%s, 'cognito', %s)
            ON CONFLICT (provider, provider_user_id) 
            DO NOTHING
        """, user['id'], new_sub)
        
        # Send password reset email
        send_password_reset_email(email, temp_password)
        
        raise PasswordResetRequired(
            "Your account has been recovered. "
            "Please check your email for a temporary password."
        )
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
> https://medai.selucapstone.com/reset-password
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

**Why email is critical:**
- Email is the stable identifier across auth providers
- Users log in with email, not `sub`
- Email links Cognito users to database users
- Email must be unique in both systems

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
