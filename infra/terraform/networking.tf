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

# ---------------------------
# Application Load Balancer
# ---------------------------

resource "aws_lb" "main" {
  name               = "${var.project_name}-${var.environment}-alb"
  internal           = false
  load_balancer_type = "application"
  security_groups    = [aws_security_group.alb.id]
  subnets            = local.alb_subnet_ids

  tags = {
    Name        = "${var.project_name}-${var.environment}-alb"
    Environment = var.environment
  }
}

# Target Group for Chat UI
resource "aws_lb_target_group" "chat_ui" {
  name        = "${var.project_name}-${var.environment}-chat-ui-tg"
  port        = 3000
  protocol    = "HTTP"
  vpc_id      = data.aws_vpc.group_vpc.id
  target_type = "ip"

  health_check {
    enabled             = true
    path                = "/"
    port                = "traffic-port"
    healthy_threshold   = 2
    unhealthy_threshold = 2
    timeout             = 5
    interval            = 30
    matcher             = "200"
  }

  tags = {
    Name        = "${var.project_name}-${var.environment}-chat-ui-tg"
    Environment = var.environment
  }
}

# Target Group for Orchestrator
resource "aws_lb_target_group" "orchestrator" {
  name        = "${var.project_name}-${var.environment}-orchestrator-tg"
  port        = 8080
  protocol    = "HTTP"
  vpc_id      = data.aws_vpc.group_vpc.id
  target_type = "ip"

  health_check {
    enabled             = true
    path                = "/health"
    port                = "traffic-port"
    healthy_threshold   = 2
    unhealthy_threshold = 2
    timeout             = 5
    interval            = 30
    matcher             = "200"
  }

  tags = {
    Name        = "${var.project_name}-${var.environment}-orchestrator-tg"
    Environment = var.environment
  }
}

# ALB Listener - HTTP redirects to HTTPS
resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.main.arn
  port              = "80"
  protocol          = "HTTP"

  default_action {
    type = "redirect"
    redirect {
      port        = "443"
      protocol    = "HTTPS"
      status_code = "HTTP_301"
    }
  }
}

# ALB Listener - HTTPS with certificate
resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.main.arn
  port              = "443"
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = "arn:aws:acm:us-east-1:387197481800:certificate/e3706d7c-dc53-42d4-ac29-86c35d6dc7dd"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.chat_ui.arn
  }
}

# Listener Rule - Route /api/* to Orchestrator
resource "aws_lb_listener_rule" "api_routes" {
  listener_arn = aws_lb_listener.https.arn
  priority     = 100

  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.orchestrator.arn
  }

  condition {
    path_pattern {
      values = ["/api/*"]
    }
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
