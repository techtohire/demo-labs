variable "aws_region" {
  description = "AWS region for the GWLB + VM-Series overlay reference lab"
  type        = string
  default     = "us-west-2"
}

variable "az" {
  description = "Primary Availability Zone (illustrative single-AZ lab; add a second AZ for production HA)"
  type        = string
  default     = "us-west-2a"
}

variable "security_vpc_cidr" {
  description = "Illustrative Security VPC CIDR"
  type        = string
  default     = "10.100.0.0/16"
}

variable "spoke_a_cidr" {
  description = "Illustrative Spoke A VPC CIDR"
  type        = string
  default     = "10.10.0.0/16"
}

variable "spoke_c_cidr" {
  description = "Illustrative Spoke C VPC CIDR"
  type        = string
  default     = "10.30.0.0/16"
}

variable "spoke_b_cidr" {
  description = "Illustrative Spoke B VPC CIDR"
  type        = string
  default     = "10.20.0.0/16"
}

variable "vmseries_ami_id" {
  description = "Palo Alto Networks VM-Series Marketplace AMI ID (PAN-OS 10.0.5+ required for overlay routing)"
  type        = string
  default     = "ami-00000000000000000"
}

variable "vmseries_instance_type" {
  description = "EC2 instance type for VM-Series firewall"
  type        = string
  default     = "m5.xlarge"
}

variable "mgmt_allowed_cidr" {
  description = "CIDR allowed to reach VM-Series management interface (replace with your admin IP/32)"
  type        = string
  default     = "203.0.113.0/24"
}
