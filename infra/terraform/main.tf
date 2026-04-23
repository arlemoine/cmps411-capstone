# ------------------------------------
# Terraform & Provider Configuration
# ------------------------------------

terraform {
  required_version = ">= 1.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    null = {
      source  = "hashicorp/null"
      version = "~> 3.0"
    }
  }

  # Backend configuration is provided via CLI flags during init
  # DEV:  -backend-config="key=dev/terraform.tfstate"
  # PROD: -backend-config="key=prod/terraform.tfstate"
  backend "s3" {}
}

provider "aws" {
  region = var.aws_region
}
