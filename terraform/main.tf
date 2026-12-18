provider "aws" {
  region = "us-east-1"
}

variable "domain" {
  type    = string
  default = "ledger.example.com"
}

resource "aws_rds_global_cluster" "ledger" {
  global_cluster_identifier = "ledger"
  engine                    = "aurora-postgresql"
  engine_version            = "15.4"
  database_name             = "ledger"
  storage_encrypted         = true
}

resource "aws_dynamodb_table" "idempotency" {
  name             = "ledger-idempotency"
  billing_mode     = "PAY_PER_REQUEST"
  hash_key         = "pk"
  stream_enabled   = true
  stream_view_type = "NEW_AND_OLD_IMAGES"
  attribute {
    name = "pk"
    type = "S"
  }
  replica {
    region_name = "us-west-2"
  }
}

resource "aws_route53_zone" "z" {
  name = var.domain
}

resource "aws_route53_health_check" "primary" {
  fqdn              = "primary.${var.domain}"
  port              = 443
  type              = "HTTPS"
  resource_path     = "/health"
  failure_threshold = 3
  request_interval  = 10
}

resource "aws_route53_record" "primary" {
  zone_id         = aws_route53_zone.z.zone_id
  name            = "api.${var.domain}"
  type            = "CNAME"
  ttl             = 30
  records         = ["primary.${var.domain}"]
  set_identifier  = "primary"
  health_check_id = aws_route53_health_check.primary.id
  failover_routing_policy {
    type = "PRIMARY"
  }
}

resource "aws_route53_record" "secondary" {
  zone_id        = aws_route53_zone.z.zone_id
  name           = "api.${var.domain}"
  type           = "CNAME"
  ttl            = 30
  records        = ["secondary.${var.domain}"]
  set_identifier = "secondary"
  failover_routing_policy {
    type = "SECONDARY"
  }
}
