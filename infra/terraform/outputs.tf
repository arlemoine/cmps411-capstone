# ECR Repository URLs
output "ecr_chat_ui_url" {
  description = "ECR repository URL for chat-ui"
  value       = aws_ecr_repository.chat_ui.repository_url
}

output "ecr_orchestrator_url" {
  description = "ECR repository URL for llm-orchestrator"
  value       = aws_ecr_repository.orchestrator.repository_url
}

output "ecr_mcp_server_url" {
  description = "ECR repository URL for mcp-server"
  value       = aws_ecr_repository.mcp_server.repository_url
}

# Load Balancer URL
output "alb_url" {
  description = "Application Load Balancer URL"
  value       = aws_lb.main.dns_name
}

# RDS Endpoint
output "rds_endpoint" {
  description = "RDS database endpoint"
  value       = aws_db_instance.main.endpoint
  sensitive   = true
}

# Cognito Outputs (Shared across environments)
output "cognito_user_pool_id" {
  description = "The ID of the Cognito User Pool (shared)"
  value       = aws_cognito_user_pool.shared_user_pool.id
}

output "cognito_client_id" {
  description = "The ID of the Cognito App Client (shared)"
  value       = aws_cognito_user_pool_client.shared_chat_ui_client.id
}

output "cognito_domain" {
  description = "The Cognito hosted UI domain"
  value       = aws_cognito_user_pool_domain.main.domain
}

output "cognito_hosted_ui_url" {
  description = "The Cognito hosted UI login URL"
  value       = "https://${aws_cognito_user_pool_domain.main.domain}.auth.us-east-1.amazoncognito.com/login?client_id=${aws_cognito_user_pool_client.shared_chat_ui_client.id}&response_type=code&redirect_uri=http%3A%2F%2Flocalhost%3A3000"
}


