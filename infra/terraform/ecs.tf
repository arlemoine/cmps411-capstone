# ----------------------------------
# ECR Repositories for Docker Images
# ----------------------------------

resource "aws_ecr_repository" "chat_ui" {
  name                 = "${var.project_name}/${var.environment}/chat-ui"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = false
  }

  tags = {
    Name        = "${var.project_name}-${var.environment}-chat-ui-repo"
    Environment = var.environment
  }
}

resource "aws_ecr_repository" "orchestrator" {
  name                 = "${var.project_name}/${var.environment}/llm-orchestrator"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = false
  }

  tags = {
    Name        = "${var.project_name}-${var.environment}-orchestrator-repo"
    Environment = var.environment
  }
}

resource "aws_ecr_repository" "mcp_server" {
  name                 = "${var.project_name}/${var.environment}/mcp-server"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = false
  }

  tags = {
    Name        = "${var.project_name}-${var.environment}-mcp-server-repo"
    Environment = var.environment
  }
}

# -------------
# ECS Cluster
# -------------

resource "aws_ecs_cluster" "main" {
  name = "${var.project_name}-${var.environment}-cluster"

  tags = {
    Name        = "${var.project_name}-${var.environment}-cluster"
    Environment = var.environment
  }
}

# -----------------------
# CloudWatch Log Groups
# -----------------------

resource "aws_cloudwatch_log_group" "mcp_server" {
  name              = "/ecs/${var.project_name}-${var.environment}/mcp-server"
  retention_in_days = 7

  tags = {
    Name        = "${var.project_name}-${var.environment}-mcp-server-logs"
    Environment = var.environment
  }
}

resource "aws_cloudwatch_log_group" "orchestrator" {
  name              = "/ecs/${var.project_name}-${var.environment}/orchestrator"
  retention_in_days = 7

  tags = {
    Name        = "${var.project_name}-${var.environment}-orchestrator-logs"
    Environment = var.environment
  }
}

resource "aws_cloudwatch_log_group" "chat_ui" {
  name              = "/ecs/${var.project_name}-${var.environment}/chat-ui"
  retention_in_days = 7

  tags = {
    Name        = "${var.project_name}-${var.environment}-chat-ui-logs"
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
  task_role_arn            = aws_iam_role.orchestrator_task_role.arn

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
          value = "https://medai.selucapstone.com"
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

  load_balancer {
    target_group_arn = aws_lb_target_group.orchestrator.arn
    container_name   = "orchestrator"
    container_port   = 8080
  }

  service_registries {
    registry_arn = aws_service_discovery_service.orchestrator.arn
  }

  tags = {
    Name        = "${var.project_name}-${var.environment}-orchestrator-service"
    Environment = var.environment
  }

  depends_on = [aws_lb_listener.https]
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

  depends_on = [aws_lb_listener.https]
}
