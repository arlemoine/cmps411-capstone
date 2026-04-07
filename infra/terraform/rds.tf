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

# Automatically creates patient_data and user_data databases after RDS is ready
resource "null_resource" "db_init" {
  depends_on = [aws_db_instance.main]

  triggers = {
    instance_id = aws_db_instance.main.id
    script_hash = filemd5("${path.module}/rds-init.sql")
  }

  provisioner "local-exec" {
    command = <<EOF
      docker run --rm \
        -v ${path.cwd}/${path.module}/rds-init.sql:/rds-init.sql \
        -e PGPASSWORD='${var.db_password}' \
        postgres:15-alpine \
        psql -h ${aws_db_instance.main.address} -U ${var.db_username} -d postgres -f /rds-init.sql
    EOF
  }
}

