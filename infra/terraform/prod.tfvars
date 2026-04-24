environment = "prod"
aws_region  = "us-east-1"

# Production uses stronger credentials (set via pipeline secret vars)
# db_password = "INJECTED_BY_PIPELINE"

# Production sizing - more resources than dev
container_cpu    = 512
container_memory = 1024

# Production SSL Certificate (TODO: Request production cert for medai-prod.selucapstone.com and update this)
ssl_certificate_arn = "arn:aws:acm:us-east-1:387197481800:certificate/PROD_CERT_ARN_REPLACE_ME"

# Production Bedrock KB (same as DEV for now)
bedrock_kb_id = "XMHIUA8DXU"
