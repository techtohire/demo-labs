resource "aws_security_group" "insecure_edge" {
  name        = "lab-insecure-edge"
  description = "Overly permissive ingress rules (intentionally misconfigured for Trivy gate demo)"

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_s3_bucket" "logs" {
  bucket = "lab-unencrypted-bucket-demo"
}
