terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
  }
}

provider "aws" {
  region = var.primary_region
}

variable "primary_region" {
  type        = string
  description = "Primary AWS region for Cloud WAN Network Manager API"
  default     = "us-east-1"
}
