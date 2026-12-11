terraform {
  required_version = ">= 1.5.0"

  required_providers {
    netbox = {
      source  = "e-breuninger/netbox"
      version = "~> 5.0"
    }
    local = {
      source  = "hashicorp/local"
      version = "~> 2.5"
    }
  }
}

# Reads NETBOX_SERVER_URL and NETBOX_API_TOKEN from the environment by default.
# Optional variables allow overriding without hardcoding credentials in HCL.
provider "netbox" {
  server_url = var.netbox_server_url
  api_token  = var.netbox_api_token
}
