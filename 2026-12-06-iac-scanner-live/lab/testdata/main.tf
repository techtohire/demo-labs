# Synthetic, intentionally vulnerable Terraform fixture for offline IaC scanning.
# Local demo only: no cloud account, no credentials, and no `terraform apply`.

terraform {
  required_version = ">= 1.5.0"
}

provider "aws" {
  region = "us-east-1"
}

# 1. Open SSH security group (0.0.0.0/0 on port 22)
resource "aws_security_group" "demo_ssh" {
  name        = "demo-lab-ssh-sg"
  description = "Synthetic security group allowing SSH from anywhere"

  ingress {
    description = "Open SSH access"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Environment = "demo-lab"
    Domain      = "example.invalid"
  }
}

# 2. Public storage bucket (public-read ACL and public access block disabled)
resource "aws_s3_bucket" "demo_public_bucket" {
  bucket = "demo-lab-public-artifacts-example-invalid"

  tags = {
    Environment = "demo-lab"
  }
}

resource "aws_s3_bucket_public_access_block" "demo_public_bucket_pab" {
  bucket = aws_s3_bucket.demo_public_bucket.id

  block_public_acls       = false
  block_public_policy     = false
  ignore_public_acls      = false
  restrict_public_buckets = false
}

resource "aws_s3_bucket_acl" "demo_public_bucket_acl" {
  bucket = aws_s3_bucket.demo_public_bucket.id
  acl    = "public-read"
}

# 3. Unencrypted storage volume (EBS volume with encrypted = false)
resource "aws_ebs_volume" "demo_data_volume" {
  availability_zone = "us-east-1a"
  size              = 20
  encrypted         = false

  tags = {
    Name        = "demo-lab-data-vol"
    Environment = "demo-lab"
  }
}

# 4. Wildcard IAM policy (Action = "*", Resource = "*")
resource "aws_iam_policy" "demo_wildcard_policy" {
  name        = "demo-lab-wildcard-policy"
  description = "Synthetic overly permissive wildcard IAM policy"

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
