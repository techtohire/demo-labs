##############################################################################
# SYNTHETIC lab Terraform for a static IaC security review.
# No cloud account is used: these files are only parsed/scanned, never applied.
# All example addresses are RFC 5737 documentation ranges.
##############################################################################

terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = "us-east-1"
}

# Documentation CIDRs (RFC 5737) for the intended admin / management networks.
variable "corp_admin_cidr" {
  description = "Office admin network (RFC5737 TEST-NET-1)"
  type        = string
  default     = "192.0.2.0/24"
}

variable "mgmt_cidr" {
  description = "Out-of-band management network (RFC5737 TEST-NET-2)"
  type        = string
  default     = "198.51.100.0/24"
}

resource "aws_vpc" "edge" {
  cidr_block = "203.0.113.0/24" # RFC5737 TEST-NET-3
  tags = { Name = "edge-vpc" }
}

# ---------------------------------------------------------------------------
# Edge security group - DELIBERATELY RISKY ingress rules.
# ---------------------------------------------------------------------------
resource "aws_security_group" "edge_web" {
  name        = "edge-web-sg"
  description = "Edge web tier"
  vpc_id      = aws_vpc.edge.id

  # RISK: SSH open to the entire internet.
  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # RISK: RDP open to the entire internet.
  ingress {
    from_port   = 3389
    to_port     = 3389
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # Intended: HTTPS from the public (acceptable for a web tier).
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "edge-web-sg" }
}

# ---------------------------------------------------------------------------
# Database security group - RISK: database port open to the world.
# ---------------------------------------------------------------------------
resource "aws_security_group" "edge_db" {
  name        = "edge-db-sg"
  description = "Edge database tier"
  vpc_id      = aws_vpc.edge.id

  # RISK: PostgreSQL open to the entire internet (should be the web tier only).
  ingress {
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "edge-db-sg" }
}

# ---------------------------------------------------------------------------
# Logs bucket - RISK: world-readable, no public-access block.
# ---------------------------------------------------------------------------
resource "aws_s3_bucket" "edge_logs" {
  bucket = "edge-flow-logs-example"
}

resource "aws_s3_bucket_acl" "edge_logs" {
  bucket = aws_s3_bucket.edge_logs.id
  acl    = "public-read"
}

# ---------------------------------------------------------------------------
# Database instance - RISK: publicly accessible, unencrypted.
# ---------------------------------------------------------------------------
resource "aws_db_instance" "edge" {
  identifier          = "edge-db"
  engine              = "postgres"
  instance_class      = "db.t3.micro"
  allocated_storage   = 20
  username            = "dbadmin"
  password            = "changeme-placeholder"
  publicly_accessible = true
  storage_encrypted   = false
  skip_final_snapshot = true
  vpc_security_group_ids = [aws_security_group.edge_db.id]
}
