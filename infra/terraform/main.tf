# ------------------------------------
# Terraform & Provider Configuration
# ------------------------------------

terraform {
  required_version = ">= 1.0"

  required_providers {
    aws = {
      source = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  backend "s3" {
    bucket = "capstone-dev-terraform"
    key    = "dev/terraform.tfstate" # This will store the state for the dev environment in a 'dev' folder within the bucket
    region = "us-east-1" # Ensure this matches your AWS provider region
    # No dynamodb_table for locking, as per your architect's recommendation
  }
}

provider "aws" {
  region = var.aws_region
}

# -----------
# Networking
# -----------

# Data source to get information about the existing group VPC by tags
data "aws_vpc" "group_vpc" {
  tags = {
    Name    = "capstone-dev-vpc"
    Project = "HealthcareAICapstone"
  }
}

# Data source to get all subnets in the group VPC
data "aws_subnets" "group_vpc" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.group_vpc.id]
  }
}

# Get details for each subnet to de-duplicate by Availability Zone for the ALB
data "aws_subnet" "details" {
  for_each = toset(data.aws_subnets.group_vpc.ids)
  id       = each.value
}

locals {
  # Group all subnet IDs by their Availability Zone.
  # This results in a map like { "us-east-1a" = ["subnet-1", "subnet-2"], ... }
  subnets_grouped_by_az = {
    for s in data.aws_subnet.details : s.availability_zone => s.id...
  }

  # Create the final list for the ALB by taking just the first subnet from each AZ's group.
  alb_subnet_ids = [
    for az, subnet_ids in local.subnets_grouped_by_az : subnet_ids[0]
  ]
}

# -----------------
# Security Groups
# -----------------

# ALB Security Group - allows traffic from internet 
resource "aws_security_group" "alb" {
  name = "${var.project_name}-${var.environment}-alb-sg"
  description = "Security group for Application Load Balancer"
  vpc_id = data.aws_vpc.group_vpc.id 

  ingress {
    from_port = 80
    to_port = 80
    protocol = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
    description = "Allow HTTP from internet"
  }

  ingress {
    from_port = 443
    to_port = 443
    protocol = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
    description = "Allow HTTPS from internet"
  }

  egress {
    from_port = 0
    to_port = 0
    protocol = "-1"
    cidr_blocks = ["0.0.0.0/0"]
    description = "Allow all outbound"
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-alb-sg"
    Environment = var.environment
  }
}

# ECS Security Group - allows traffic from ALB 
resource "aws_security_group" "ecs" {
  name = "${var.project_name}-${var.environment}-ecs-sg"
  description = "Security group for ECS tasks"
  vpc_id = data.aws_vpc.group_vpc.id 

  ingress {
    from_port = 0
    to_port = 65535
    protocol = "tcp"
    security_groups = [aws_security_group.alb.id]
    description = "Allow traffic from ALB"
  }

  egress {
    from_port = 0
    to_port = 0
    protocol = "-1"
    cidr_blocks = ["0.0.0.0/0"]
    description = "Allow all outbound"
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-ecs-sg"
    Environment = var.environment
  }
}

# RDS Security Group - allows traffic from ECS only 
resource "aws_security_group" "rds" {
  name = "${var.project_name}-${var.environment}-rds-sg"
  description = "Security grouop for RDS database"
  vpc_id = data.aws_vpc.group_vpc.id 

  ingress {
    from_port = 5432
    to_port = 5432
    protocol = "tcp"
    security_groups = [aws_security_group.ecs.id]
    description = "Allow PostgreSQL from ECS"
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-rds-sg"
    Environment = var.environment
  }
}

# --------------
# RDS Database
# --------------

# RDS PostgreSQL Database 
resource "aws_db_instance" "main" {
  identifier = "${var.project_name}-${var.environment}-db"
  engine = "postgres"
  engine_version = "15"
  instance_class = "db.t3.micro" # Smallest/cheapest 

  allocated_storage = 20
  storage_type = "gp3"

  db_name = var.db_name
  username = var.db_username
  password = var.db_password

  db_subnet_group_name = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.rds.id]

  skip_final_snapshot = true # For dev environment 
  publicly_accessible = false

  tags = {
    Name = "${var.project_name}-${var.environment}-db"
    Environment = var.environment
  }
}

# DB Subnet Group - tells RDS which subnets to use 
resource "aws_db_subnet_group" "main" {
  name = "${var.project_name}-${var.environment}-db-subnet-group"
  subnet_ids = data.aws_subnets.group_vpc.ids 

  tags = {
    Name = "${var.project_name}-${var.environment}-db-subnet-group"
    Environment = var.environment
  }
}

# ----------------------------------
# ECR Repositories for Docker Images
# ----------------------------------

resource "aws_ecr_repository" "chat_ui" {
  name = "${var.project_name}/${var.environment}/chat-ui"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = false
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-chat-ui-repo"
    Environment = var.environment
  }
}

resource "aws_ecr_repository" "orchestrator" {
  name = "${var.project_name}/${var.environment}/llm-orchestrator"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = false
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-orchestrator-repo"
    Environment = var.environment
  }
}

resource "aws_ecr_repository" "mcp_server" {
  name = "${var.project_name}/${var.environment}/mcp-server"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = false
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-mcp-server-repo"
    Environment = var.environment
  }
}

# -------------
# ECS Cluster
# -------------

resource "aws_ecs_cluster" "main" {
  name = "${var.project_name}-${var.environment}-cluster"

  tags = {
    Name = "${var.project_name}-${var.environment}-cluster"
    Environment = var.environment
  }
}

# ---------------------------------
# IAM Role for ECS Task Execution
# ---------------------------------

resource "aws_iam_role" "ecs_task_execution_role" {
  name = "${var.project_name}-${var.environment}-ecs-task-execution-role"
  
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ecs-tasks.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Name = "${var.project_name}-${var.environment}-ecs-task-execution-role"
    Environment = var.environment
  }
}

# Attach AWS managed policy for ECS task execution
resource "aws_iam_role_policy_attachment" "ecs_task_execution_role_policy" {
  role = aws_iam_role.ecs_task_execution_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# ---------------------------------
# IAM Role for Orchestrator Task
# ---------------------------------

resource "aws_iam_role" "orchestrator_task_role" {
  name = "${var.project_name}-${var.environment}-orchestrator-task-role"
  
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ecs-tasks.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Name        = "${var.project_name}-${var.environment}-orchestrator-task-role"
    Environment = var.environment
  }
}

resource "aws_iam_policy" "orchestrator_bedrock_policy" {
  name        = "${var.project_name}-${var.environment}-orchestrator-bedrock-policy"
  description = "IAM policy for ECS Orchestrator to access AWS Bedrock"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel",
          "bedrock:RetrieveAndGenerate",
          "bedrock:Retrieve",
          "bedrock:ListFoundationModels",
          "bedrock:ListKnowledgeBases",
          "bedrock:GetFoundationModel",
          "bedrock:GetKnowledgeBase"
        ],
        Resource = "*"
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "orchestrator_bedrock_policy_attachment" {
  role       = aws_iam_role.orchestrator_task_role.name
  policy_arn = aws_iam_policy.orchestrator_bedrock_policy.arn
}

# ---------------------------
# Application Load Balancer
# ---------------------------

resource "aws_lb" "main" {
  name = "${var.project_name}-${var.environment}-alb"
  internal = false
  load_balancer_type = "application"
  security_groups = [aws_security_group.alb.id]
  subnets = local.alb_subnet_ids

  tags = {
    Name = "${var.project_name}-${var.environment}-alb"
    Environment = var.environment
  }
}

# Target Group for Chat UI
resource "aws_lb_target_group" "chat_ui" {
  name = "${var.project_name}-${var.environment}-chat-ui-tg"
  port = 3000
  protocol = "HTTP"
  vpc_id = data.aws_vpc.group_vpc.id 
  target_type = "ip"

  health_check {
    enabled = true
    path = "/"
    port = "traffic-port"
    healthy_threshold = 2 
    unhealthy_threshold = 2 
    timeout = 5 
    interval = 30 
    matcher = "200"
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-chat-ui-tg"
    Environment = var.environment
  }
}

# ALB Listener - routes traffic to Chat UI
resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.main.arn 
  port = "80"
  protocol = "HTTP"

    default_action {
      type = "redirect"
      redirect {
        port        = "443"
        protocol    = "HTTPS"
        status_code = "HTTP_301"
      }
    }
}

# -----------------------
# CloudWatch Log Groups
# -----------------------

resource "aws_cloudwatch_log_group" "mcp_server" {
  name = "/ecs/${var.project_name}-${var.environment}/mcp-server"
  retention_in_days = 7

  tags = {
    Name = "${var.project_name}-${var.environment}-mcp-server-logs"
    Environment = var.environment
  }
}

resource "aws_cloudwatch_log_group" "orchestrator" {
  name = "/ecs/${var.project_name}-${var.environment}/orchestrator"
  retention_in_days = 7

  tags = {
    Name = "${var.project_name}-${var.environment}-orchestrator-logs"
    Environment = var.environment
  }
}

resource "aws_cloudwatch_log_group" "chat_ui" {
  name = "/ecs/${var.project_name}-${var.environment}/chat-ui"
  retention_in_days = 7

  tags = {
    Name = "${var.project_name}-${var.environment}-chat-ui-logs"
    Environment = var.environment
  }
}

# ----------------------
# ECS Task Definitions
# ----------------------

# MCP Server
resource "aws_ecs_task_definition" "mcp_server" {
  family                   = "${var.project_name}-${var.environment}-mcp-server"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = var.container_cpu
  memory                   = var.container_memory
  execution_role_arn       = aws_iam_role.ecs_task_execution_role.arn

  container_definitions = jsonencode([
    {
      name      = "mcp-server"
      image     = "${aws_ecr_repository.mcp_server.repository_url}:latest"
      essential = true

      portMappings = [
        {
          containerPort = 8000
          protocol      = "tcp"
        }
      ]

      environment = [
        {
          name  = "DATABASE_URL"
          value = "postgresql://${var.db_username}:${var.db_password}@${aws_db_instance.main.endpoint}/patient_data"
        }
      ]

      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.mcp_server.name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "ecs"
        }
      }
    }
  ])

  tags = {
    Name        = "${var.project_name}-${var.environment}-mcp-server-task"
    Environment = var.environment
  }
}

# Orchestrator
resource "aws_ecs_task_definition" "orchestrator" {
  family                   = "${var.project_name}-${var.environment}-orchestrator"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = var.container_cpu
  memory                   = var.container_memory
  execution_role_arn       = aws_iam_role.ecs_task_execution_role.arn
  task_role_arn            = aws_iam_role.orchestrator_task_role.arn # Add this line

  container_definitions = jsonencode([
    {
      name      = "orchestrator"
      image     = "${aws_ecr_repository.orchestrator.repository_url}:latest"
      essential = true

      portMappings = [
        {
          containerPort = 8080
          protocol      = "tcp"
        }
      ]

      environment = [
        {
          name  = "MCP_SERVER_URL"
          value = "http://mcp-server.${var.project_name}-${var.environment}.local:8000"
        },
        {
          name  = "USER_DB_URL"
          value = "postgresql://${var.db_username}:${var.db_password}@${aws_db_instance.main.endpoint}/user_data"
        },
        {
          name  = "COGNITO_REGION"
          value = var.aws_region
        },
        {
          name  = "COGNITO_USER_POOL_ID"
          value = aws_cognito_user_pool.dev_user_pool.id
        },
        {
          name  = "COGNITO_CLIENT_ID"
          value = aws_cognito_user_pool_client.dev_chat_ui_client.id
        },
        {
          name  = "DEV_MODE"
          value = "true"
        },
        {
          name  = "BEDROCK_MODEL_ID"
          value = "us.anthropic.claude-sonnet-4-6"
        },
        {
          name  = "BEDROCK_KB_ID"
          value = "XMHIUA8DXU"
        }
      ]

      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.orchestrator.name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "ecs"
        }
      }
    }
  ])

  tags = {
    Name        = "${var.project_name}-${var.environment}-orchestrator-task"
    Environment = var.environment
  }
}

# Chat UI
resource "aws_ecs_task_definition" "chat_ui" {
  family                   = "${var.project_name}-${var.environment}-chat-ui"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = var.container_cpu
  memory                   = var.container_memory
  execution_role_arn       = aws_iam_role.ecs_task_execution_role.arn

  container_definitions = jsonencode([
    {
      name      = "chat-ui"
      image     = "${aws_ecr_repository.chat_ui.repository_url}:latest"
      essential = true

      portMappings = [
        {
          containerPort = 3000
          protocol      = "tcp"
        }
      ]

      environment = [
        {
          name  = "VITE_API_BASE_URL"
          value = "http://orchestrator.${var.project_name}-${var.environment}.local:8080"
        }
      ]

      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.chat_ui.name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "ecs"
        }
      }
    }
  ])

  tags = {
    Name        = "${var.project_name}-${var.environment}-chat-ui-task"
    Environment = var.environment
  }
}

# -------------------
# Service Discovery
# -------------------

# Service Discovery Namespace
resource "aws_service_discovery_private_dns_namespace" "main" {
  name        = "${var.project_name}-${var.environment}.local"
  description = "Private DNS namespace for service discovery"
  vpc         = data.aws_vpc.group_vpc.id
}

# Service Discovery Service - MCP Server
resource "aws_service_discovery_service" "mcp_server" {
  name = "mcp-server"

  dns_config {
    namespace_id = aws_service_discovery_private_dns_namespace.main.id

    dns_records {
      ttl  = 10
      type = "A"
    }
  }

  health_check_custom_config {
    failure_threshold = 1
  }
}

# Service Discovery Service - Orchestrator
resource "aws_service_discovery_service" "orchestrator" {
  name = "orchestrator"

  dns_config {
    namespace_id = aws_service_discovery_private_dns_namespace.main.id

    dns_records {
      ttl  = 10
      type = "A"
    }
  }

  health_check_custom_config {
    failure_threshold = 1
  }
}

# --------------
# ECS Services
# --------------

# ECS Service - MCP Server
resource "aws_ecs_service" "mcp_server" {
  name            = "${var.project_name}-${var.environment}-mcp-server"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.mcp_server.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = data.aws_subnets.group_vpc.ids
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  service_registries {
    registry_arn = aws_service_discovery_service.mcp_server.arn
  }

  tags = {
    Name        = "${var.project_name}-${var.environment}-mcp-server-service"
    Environment = var.environment
  }
}

# ECS Service - Orchestrator
resource "aws_ecs_service" "orchestrator" {
  name            = "${var.project_name}-${var.environment}-orchestrator"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.orchestrator.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = data.aws_subnets.group_vpc.ids
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  service_registries {
    registry_arn = aws_service_discovery_service.orchestrator.arn
  }

  tags = {
    Name        = "${var.project_name}-${var.environment}-orchestrator-service"
    Environment = var.environment
  }
}

# ECS Service - Chat UI
resource "aws_ecs_service" "chat_ui" {
  name            = "${var.project_name}-${var.environment}-chat-ui"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.chat_ui.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = data.aws_subnets.group_vpc.ids
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.chat_ui.arn
    container_name   = "chat-ui"
    container_port   = 3000
  }

  tags = {
    Name        = "${var.project_name}-${var.environment}-chat-ui-service"
    Environment = var.environment
  }

  depends_on = [aws_lb_listener.http]
}
