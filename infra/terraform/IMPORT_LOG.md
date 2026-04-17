# Terraform Import Log

## 2026-04-17: HTTPS Listener Import

Imported existing manually-created HTTPS listener into Terraform state to avoid recreation.

```bash
terraform import aws_lb_listener.https arn:aws:elasticloadbalancing:us-east-1:387197481800:listener/app/healthcare-ai-dev-alb/ba113471cf7c2313/a65452f553cea365
```

**Reason**: Listener was created manually before Terraform management. Import allows Terraform to manage it without recreating (no downtime).
