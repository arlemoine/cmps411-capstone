# --------------
# RDS Database
# --------------

# RDS PostgreSQL Database 
resource "aws_db_instance" "main" {
  identifier     = "${var.project_name}-${var.environment}-db"
  engine         = "postgres"
  engine_version = "15"
  instance_class = "db.t3.micro" # Smallest/cheapest 

  allocated_storage = 20
  storage_type      = "gp3"

  db_name  = var.db_name
  username = var.db_username
  password = var.db_password

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.rds.id]

  skip_final_snapshot = true # For dev environment 
  publicly_accessible = false

  tags = {
    Name        = "${var.project_name}-${var.environment}-db"
    Environment = var.environment
  }
}

# DB Subnet Group - tells RDS which subnets to use 
resource "aws_db_subnet_group" "main" {
  name       = "${var.project_name}-${var.environment}-db-subnet-group"
  subnet_ids = data.aws_subnets.group_vpc.ids

  tags = {
    Name        = "${var.project_name}-${var.environment}-db-subnet-group"
    Environment = var.environment
  }
}

# -----------------------------
# Database Initialization
# -----------------------------

# One-time ECS Task to create patient_data and user_data databases
resource "aws_ecs_task_definition" "db_init" {
  family                   = "${var.project_name}-${var.environment}-db-init"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.ecs_task_execution_role.arn

  container_definitions = jsonencode([
    {
      name  = "db-init"
      image = "postgres:15-alpine"
      command = [
        "sh", "-c",
        "echo '${base64encode(file("${path.module}/rds-init.sql"))}' | base64 -d | PGPASSWORD='${var.db_password}' psql -h ${aws_db_instance.main.address} -U ${var.db_username} -d postgres"
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.mcp_server.name # Reuse existing log group
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "db-init"
        }
      }
    }
  ])

  tags = {
    Name        = "${var.project_name}-${var.environment}-db-init-task"
    Environment = var.environment
  }
}

# Automatically triggers the ECS Task after RDS is ready
resource "null_resource" "db_init" {
  depends_on = [aws_db_instance.main]

  triggers = {
    instance_id = aws_db_instance.main.id
    script_hash = filemd5("${path.module}/rds-init.sql")
  }

  provisioner "local-exec" {
    command = <<EOF
      cat > /tmp/ecs-task-${aws_db_instance.main.id}.json <<'EOJSON'
${jsonencode({
  cluster        = aws_ecs_cluster.main.name
  taskDefinition = aws_ecs_task_definition.db_init.arn
  launchType     = "FARGATE"
  networkConfiguration = {
    awsvpcConfiguration = {
      subnets        = data.aws_subnets.group_vpc.ids
      securityGroups = [aws_security_group.ecs.id]
      assignPublicIp = "ENABLED"
    }
  }
})}
EOJSON
      aws ecs run-task --cli-input-json file:///tmp/ecs-task-${aws_db_instance.main.id}.json --region ${var.aws_region}
      rm -f /tmp/ecs-task-${aws_db_instance.main.id}.json
    EOF
  }
}


