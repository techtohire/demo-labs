resource "aws_security_group" "hardened_edge" {
  name        = "lab-hardened-edge"
  description = "Least-privilege ingress restricted to internal RFC 1918 management CIDR"

  ingress {
    description = "SSH from internal management subnet only"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["10.70.20.0/24"]
  }

  egress {
    description = "HTTPS egress to internal repository subnet only"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["10.70.20.0/24"]
  }
}
