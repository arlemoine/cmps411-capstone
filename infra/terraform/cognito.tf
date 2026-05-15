# ---------------------------------
# AWS Cognito User Pool & Client
# ---------------------------------
# DEV creates these resources, PROD references existing ones

# For DEV: Create new user pool
resource "aws_cognito_user_pool" "dev_user_pool" {
  count = var.environment == "dev" ? 1 : 0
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

# For PROD: Reference existing user pool
data "aws_cognito_user_pool" "existing" {
  count        = var.environment == "prod" ? 1 : 0
  user_pool_id = "us-east-1_XBinEf5oU"
}

# For PROD: Reference existing client
data "aws_cognito_user_pool_client" "existing" {
  count        = var.environment == "prod" ? 1 : 0
  client_id    = "7g0gh4hagq65jmsd4pc3ka7bu6"
  user_pool_id = "us-east-1_XBinEf5oU"
}

# Local values to use the correct resources based on environment
locals {
  user_pool_id = var.environment == "dev" ? aws_cognito_user_pool.dev_user_pool[0].id : data.aws_cognito_user_pool.existing[0].id
  client_id    = var.environment == "dev" ? aws_cognito_user_pool_client.dev_chat_ui_client[0].id : data.aws_cognito_user_pool_client.existing[0].id
}

resource "aws_cognito_user_pool_domain" "main" {
  count        = var.environment == "dev" ? 1 : 0
  domain       = "us-east-1xbinef5ou"
  user_pool_id = local.user_pool_id
}

resource "aws_cognito_user_pool_client" "dev_chat_ui_client" {
  count        = var.environment == "dev" ? 1 : 0
  name         = "dev-chat-ui-client"
  user_pool_id = local.user_pool_id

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
    "https://medai-prod.selucapstone.com",
    "https://healthcare-ai-prod-alb-852845487.us-east-1.elb.amazonaws.com"
  ]

  logout_urls = [
    "http://localhost:3000",
    "https://medai.selucapstone.com",
    "https://medai-prod.selucapstone.com",
    "https://healthcare-ai-prod-alb-852845487.us-east-1.elb.amazonaws.com"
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
# User Groups (DEV only - already exist in shared pool)
# ---------------------------------

resource "aws_cognito_user_group" "admins" {
  count        = var.environment == "dev" ? 1 : 0
  name         = "admins"
  user_pool_id = local.user_pool_id
  description  = "System administrators"
}

resource "aws_cognito_user_group" "users" {
  count        = var.environment == "dev" ? 1 : 0
  name         = "users"
  user_pool_id = local.user_pool_id
  description  = "Regular users"
}

# ---------------------------------
# Test Users (DEV only - already exist in shared pool)
# ---------------------------------

resource "aws_cognito_user" "sysadmin" {
  count        = var.environment == "dev" ? 1 : 0
  user_pool_id = local.user_pool_id
  username     = "sysadmin"

  attributes = {
    email          = "admin@selucapstone.com"
    email_verified = true
  }
}

resource "aws_cognito_user" "testuser" {
  count        = var.environment == "dev" ? 1 : 0
  user_pool_id = local.user_pool_id
  username     = "testuser"

  attributes = {
    email          = "test@selucapstone.com"
    email_verified = true
  }
}

# Assign users to groups (DEV only)
resource "aws_cognito_user_in_group" "sysadmin_to_admins" {
  count        = var.environment == "dev" ? 1 : 0
  user_pool_id = local.user_pool_id
  group_name   = aws_cognito_user_group.admins[0].name
  username     = aws_cognito_user.sysadmin[0].username
}

resource "aws_cognito_user_in_group" "testuser_to_users" {
  count        = var.environment == "dev" ? 1 : 0
  user_pool_id = local.user_pool_id
  group_name   = aws_cognito_user_group.users[0].name
  username     = aws_cognito_user.testuser[0].username
}
