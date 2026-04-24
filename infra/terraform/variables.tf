variable "aws_region" {
  description = "AWS region to deploy resources"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
  default     = "dev"
}

variable "project_name" {
  description = "Project name for resource naming"
  type        = string
  default     = "healthcare-ai"
}

variable "db_name" {

  description = "Initial database name for RDS (postgres default, app creates patient_data and user_data)"

  type = string

  default = "postgres"

}

variable "db_username" {
  description = "Database master username"
  type        = string
  default     = "dbadmin"
}

variable "db_password" {
  description = "Database master password"
  type        = string
  sensitive   = true
  # This is set in terraform.tfvars
}

variable "container_cpu" {
  description = "CPU units for containers (1024 = 1 vCPU)"
  type        = number
  default     = 256
}

variable "container_memory" {
  description = "Memory for containers in MB"
  type        = number
  default     = 512
}

variable "ssl_certificate_arn" {
  description = "ARN of ACM SSL certificate for ALB HTTPS listener"
  type        = string
  default     = "arn:aws:acm:us-east-1:387197481800:certificate/e3706d7c-dc53-42d4-ac29-86c35d6dc7dd"
}

variable "bedrock_kb_id" {
  description = "Bedrock Knowledge Base ID for RAG queries"
  type        = string
  default     = "XMHIUA8DXU"
}
