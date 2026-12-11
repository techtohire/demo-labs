# Synthetic Terraform AWS stack for offline Prowler 5.55.0 IaC posture scanning (NO cloud account used)
terraform {
  required_version = ">= 1.5.0"
}

provider "aws" {
  region = "us-east-1"
}

resource "aws_s3_bucket" "telemetry_archive" {
  bucket = "lab-netops-telemetry-archive-5737"
}

resource "aws_s3_bucket_acl" "telemetry_archive_acl" {
  bucket = aws_s3_bucket.telemetry_archive.id
  acl    = "public-read"
}

resource "aws_security_group" "edge_admin_sg" {
  name        = "lab-edge-admin-sg"
  description = "Overly permissive lab admin security group"

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 3389
    to_port     = 3389
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_db_instance" "netops_db" {
  identifier          = "lab-netops-pg"
  engine              = "postgres"
  instance_class      = "db.t3.micro"
  allocated_storage   = 20
  storage_encrypted   = false
  publicly_accessible = true
  backup_retention_period = 0
}

resource "aws_iam_policy" "overprivileged_bot" {
  name = "lab-overprivileged-automation"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "*"
        Resource = "*"
      }
    ]
  })
}
