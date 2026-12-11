# Hardened Terraform AWS stack for post-remediation offline Prowler 5.55.0 IaC verification
terraform {
  required_version = ">= 1.5.0"
}

provider "aws" {
  region = "us-east-1"
}

resource "aws_s3_bucket" "telemetry_archive" {
  bucket = "lab-netops-telemetry-archive-5737"
}

resource "aws_s3_bucket_public_access_block" "telemetry_archive_pab" {
  bucket                  = aws_s3_bucket.telemetry_archive.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "telemetry_archive_enc" {
  bucket = aws_s3_bucket.telemetry_archive.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
  }
}

resource "aws_s3_bucket_versioning" "telemetry_archive_ver" {
  bucket = aws_s3_bucket.telemetry_archive.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_security_group" "edge_admin_sg" {
  name        = "lab-edge-admin-sg"
  description = "Restricted management security group (RFC 5737 jump net only)"

  ingress {
    description = "SSH from RFC 5737 management bastion only"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["192.0.2.0/24"]
  }
}

resource "aws_db_instance" "netops_db" {
  identifier              = "lab-netops-pg"
  engine                  = "postgres"
  instance_class          = "db.t3.micro"
  allocated_storage       = 20
  storage_encrypted       = true
  publicly_accessible     = false
  backup_retention_period = 14
  deletion_protection     = true
}

resource "aws_iam_policy" "least_priv_bot" {
  name = "lab-readonly-telemetry-automation"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:ListBucket"]
        Resource = ["arn:aws:s3:::lab-netops-telemetry-archive-5737", "arn:aws:s3:::lab-netops-telemetry-archive-5737/*"]
      }
    ]
  })
}
