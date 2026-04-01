# Automatic RDS Database Initialization
# This runs the database creation and schema scripts automatically after RDS is provisioned

# Create databases and load schemas automatically
resource "terraform_data" "rds_init" {
  # Trigger on RDS endpoint change (when RDS is created/replaced)
  triggers_replace = {
    rds_endpoint = aws_db_instance.main.endpoint
  }

  # Wait for RDS to be ready
  depends_on = [aws_db_instance.main]

  # Run initialization script
  provisioner "local-exec" {
    command = <<-EOT
      echo "Waiting for RDS to be ready..."
      sleep 30

      echo "Creating databases..."
      PGPASSWORD='${var.db_password}' psql \
        -h ${split(":", aws_db_instance.main.endpoint)[0]} \
        -U ${var.db_username} \
        -d postgres \
        -c "CREATE DATABASE patient_data;" || echo "patient_data may already exist"

      PGPASSWORD='${var.db_password}' psql \
        -h ${split(":", aws_db_instance.main.endpoint)[0]} \
        -U ${var.db_username} \
        -d postgres \
        -c "CREATE DATABASE user_data;" || echo "user_data may already exist"

      echo "Loading patient_data schema..."
      PGPASSWORD='${var.db_password}' psql \
        -h ${split(":", aws_db_instance.main.endpoint)[0]} \
        -U ${var.db_username} \
        -d patient_data \
        -f ${path.module}/../docker/init/01-schema-patients.sql

      echo "Loading patient seed data..."
      PGPASSWORD='${var.db_password}' psql \
        -h ${split(":", aws_db_instance.main.endpoint)[0]} \
        -U ${var.db_username} \
        -d patient_data \
        -f ${path.module}/../docker/init/02-seed-patients.sql

      echo "Loading user_data schema..."
      PGPASSWORD='${var.db_password}' psql \
        -h ${split(":", aws_db_instance.main.endpoint)[0]} \
        -U ${var.db_username} \
        -d user_data \
        -f ${path.module}/../docker/init/03-schema-users.sql

      echo "RDS initialization complete!"
    EOT

    environment = {
      PGHOST = split(":", aws_db_instance.main.endpoint)[0]
      PGUSER = var.db_username
    }
  }
}

# Output to confirm initialization
output "rds_initialization_status" {
  description = "Status of RDS database initialization"
  value = "Databases created and schemas loaded automatically"
  depends_on = [terraform_data.rds_init]
}
