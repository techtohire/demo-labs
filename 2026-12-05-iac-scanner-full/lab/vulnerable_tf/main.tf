# Synthetic AWS Terraform module (intentionally misconfigured for local iac-scanner lab)
terraform {
  required_version = ">= 1.5.0"
}

resource "aws_security_group" "netops_bastion_sg" {
  name        = "netops-bastion-sg"
  description = "Allow SSH from anywhere (intentionally risky lab fixture)"

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_s3_bucket" "netops_config_backups" {
  bucket = "synthetic-netops-backups-lab-2026"
  acl    = "public-read"
}

resource "aws_db_instance" "netops_inventory_db" {
  identifier          = "netops-inventory-db"
  engine              = "postgres"
  instance_class      = "db.t3.micro"
  allocated_storage   = 20
  username            = "netadmin"
  password            = "HardcodedLabDbPass2026!"
  publicly_accessible = true
  storage_encrypted   = false
  skip_final_snapshot = true
}
