terraform {
  required_version = ">= 1.8.0"
  required_providers {
    vyos = {
      source  = "foltik/vyos"
      version = "~> 0.3.4"
    }
  }
}
