terraform {
  required_version = ">= 1.7.0"
  required_providers {
    panos = {
      source  = "PaloAltoNetworks/panos"
      version = "~> 2.0.0"
    }
  }
}

provider "panos" {
  hostname                = var.panos_hostname
  api_key                 = var.panos_api_key
  skip_verify_certificate = true
}
