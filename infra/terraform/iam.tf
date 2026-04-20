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
    Name        = "${var.project_name}-${var.environment}-ecs-task-execution-role"
    Environment = var.environment
  }
}

# Attach AWS managed policy for ECS task execution
resource "aws_iam_role_policy_attachment" "ecs_task_execution_role_policy" {
  role       = aws_iam_role.ecs_task_execution_role.name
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
          "bedrock:InvokeModelWithResponseStream",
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

# ---------------------------------
# IAM Role for MCP Server Task
# ---------------------------------

resource "aws_iam_role" "mcp_task_role" {
  name = "${var.project_name}-${var.environment}-mcp-task-role"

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
    Name        = "${var.project_name}-${var.environment}-mcp-task-role"
    Environment = var.environment
  }
}

