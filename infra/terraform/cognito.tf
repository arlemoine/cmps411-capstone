# ---------------------------------
# AWS Cognito User Pool & Client
# ---------------------------------

resource "aws_cognito_user_pool" "dev_user_pool" {
  name = "capstone-user-pool"

  # User identification settings
  auto_verified_attributes = ["email"]

  # Password policy (matching manual config)
  password_policy {
    minimum_length    = 8
    require_lowercase = true
    require_numbers   = true
    require_symbols   = true
    require_uppercase = true
  }

  # Schema definition for email
  schema {
    attribute_data_type      = "String"
    developer_only_attribute = false
    mutable                  = true
    name                     = "email"
    required                 = true

    string_attribute_constraints {
      min_length = 0
      max_length = 2048
    }
  }

  tags = {
    Name        = "${var.project_name}-${var.environment}-user-pool"
    Environment = var.environment
  }
}

resource "aws_cognito_user_pool_domain" "main" {
  domain       = "us-east-1xbinef5ou"
  user_pool_id = aws_cognito_user_pool.dev_user_pool.id
}

resource "aws_cognito_user_pool_client" "dev_chat_ui_client" {
  name         = "dev-chat-ui-client"
  user_pool_id = aws_cognito_user_pool.dev_user_pool.id

  # Match precisely to existing resource to avoid replacement
  generate_secret = false

  # OAuth settings - precisely matching manual configuration observed in state
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]                     # Removed implicit to align
  allowed_oauth_scopes                 = ["email", "openid", "phone"] # Changed profile to phone to align
  supported_identity_providers         = ["COGNITO"]

  # Explicit auth flows
  explicit_auth_flows = [
    "ALLOW_REFRESH_TOKEN_AUTH",
    "ALLOW_USER_AUTH",
    "ALLOW_USER_SRP_AUTH",
    "ALLOW_ADMIN_USER_PASSWORD_AUTH"
  ]

  # Redirect URLs (DEV and PROD)
  callback_urls = [
    "http://localhost:3000",
    "https://medai.selucapstone.com",
    "https://medai-prod.selucapstone.com"
  ]

  logout_urls = [
    "http://localhost:3000",
    "https://medai.selucapstone.com",
    "https://medai-prod.selucapstone.com"
  ]

  # Validity settings
  access_token_validity  = 60
  id_token_validity      = 60
  refresh_token_validity = 5

  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "days"
  }
}

# ---------------------------------
# User Groups
# ---------------------------------

resource "aws_cognito_user_group" "admins" {
  name         = "admins"
  user_pool_id = aws_cognito_user_pool.dev_user_pool.id
  description  = "System administrators"
}

resource "aws_cognito_user_group" "users" {
  name         = "users"
  user_pool_id = aws_cognito_user_pool.dev_user_pool.id
  description  = "Regular users"
}

# ---------------------------------
# Test Users
# ---------------------------------

resource "aws_cognito_user" "sysadmin" {
  user_pool_id = aws_cognito_user_pool.dev_user_pool.id
  username     = "sysadmin"

  attributes = {
    email          = "admin@selucapstone.com"
    email_verified = true
  }
}

resource "aws_cognito_user" "testuser" {
  user_pool_id = aws_cognito_user_pool.dev_user_pool.id
  username     = "testuser"

  attributes = {
    email          = "test@selucapstone.com"
    email_verified = true
  }
}

# Assign users to groups
resource "aws_cognito_user_in_group" "sysadmin_to_admins" {
  user_pool_id = aws_cognito_user_pool.dev_user_pool.id
  group_name   = aws_cognito_user_group.admins.name
  username     = aws_cognito_user.sysadmin.username
}

resource "aws_cognito_user_in_group" "testuser_to_users" {
  user_pool_id = aws_cognito_user_pool.dev_user_pool.id
  group_name   = aws_cognito_user_group.users.name
  username     = aws_cognito_user.testuser.username
}
