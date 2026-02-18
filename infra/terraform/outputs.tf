# ECR Repository URLs
output "ecr_chat_ui_url" {
  description = "ECR repository URL for chat-ui"
  value = aws_ecr_repository.chat_ui.repository_url
}

output "ecr_orchestrator_url" {
  description = "ECR repository URL for llm-orchestrator"
  value = aws_ecr_repository.orchestrator.repository_url
}

output "ecr_mcp_server_url" {
  description = "ECR repository URL for mcp-server"
  value = aws_ecr_repository.mcp_server.repository_url
}

# Load Balancer URL
output "alb_url" {
  description = "Application Load Balancer URL"
  value = aws_lb.main.dns_name
}

# RDS Endpoint
output "rds_endpoint" {
  description = "RDS database endpoint"
  value = aws_db_instance.main.endpoint
  sensitive = true
}


