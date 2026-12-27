terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.100.0"
    }
  }
}

provider "aws" {
  region                      = var.aws_region
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true
  access_key                  = "mock"
  secret_key                  = "mock"
}

variable "aws_region" {
  description = "Primary AWS Region hosting the Direct Connect Gateway control plane"
  type        = string
  default     = "us-east-1"
}

variable "dx_gw_asn" {
  description = "Private BGP ASN assigned to the global Direct Connect Gateway (64512-65534)"
  type        = number
  default     = 64512
}

variable "nyc_dx_connection_id" {
  description = "Existing AWS Direct Connect connection ID at New York / Ashburn PoP"
  type        = string
  default     = "dxcon-0123456789abcdef0"
}

variable "fra_dx_connection_id" {
  description = "Existing AWS Direct Connect connection ID at Frankfurt PoP"
  type        = string
  default     = "dxcon-0fedcba9876543210"
}

variable "nyc_bgp_auth_key" {
  description = "BGP MD5 authentication key for NYC Private VIF (inject via TF_VAR in production)"
  type        = string
  sensitive   = true
  default     = "CHANGE-ME-IN-VAULT-NYC-MD5"
}

variable "fra_bgp_auth_key" {
  description = "BGP MD5 authentication key for Frankfurt Private VIF (inject via TF_VAR in production)"
  type        = string
  sensitive   = true
  default     = "CHANGE-ME-IN-VAULT-FRA-MD5"
}

# 1. Global AWS Direct Connect Gateway anchoring SiteLink PoP-to-PoP private WAN routing
resource "aws_dx_gateway" "global_wan" {
  name            = "corp-sitelink-global-dxgw"
  amazon_side_asn = tostring(var.dx_gw_asn)
}

# 2. New York Private VIF with SiteLink ENABLED (Routes directly to Frankfurt over AWS backbone!)
resource "aws_dx_private_virtual_interface" "nyc_sitelink_vif" {
  connection_id  = var.nyc_dx_connection_id
  dx_gateway_id  = aws_dx_gateway.global_wan.id
  name           = "vif-nyc-dc-sitelink"
  vlan           = 110
  address_family = "ipv4"
  bgp_asn        = 65101
  bgp_auth_key   = var.nyc_bgp_auth_key
  amazon_address = "169.254.110.1/30"
  customer_address = "169.254.110.2/30"
  # Private VIF supports 1500 or 9001 jumbo MTU (Transit VIF supports 1500 or 8500)
  mtu            = 9001

  # Enables shortest-path PoP-to-PoP forwarding across AWS global backbone (bypasses AWS Regions!)
  sitelink_enabled = true

  tags = {
    Site    = "NYC-DC1"
    Purpose = "DirectConnect-SiteLink-Global-WAN"
  }
}

# 3. Frankfurt Private VIF with SiteLink ENABLED (Distinct customer ASN 65202 -> Zero AS-Path Loop!)
resource "aws_dx_private_virtual_interface" "fra_sitelink_vif" {
  connection_id  = var.fra_dx_connection_id
  dx_gateway_id  = aws_dx_gateway.global_wan.id
  name           = "vif-fra-dc-sitelink"
  vlan           = 120
  address_family = "ipv4"
  bgp_asn        = 65202
  bgp_auth_key   = var.fra_bgp_auth_key
  amazon_address = "169.254.120.1/30"
  customer_address = "169.254.120.2/30"
  mtu            = 9001

  sitelink_enabled = true

  tags = {
    Site    = "FRA-DC2"
    Purpose = "DirectConnect-SiteLink-Global-WAN"
  }
}

# 4. Optional Transit VIF with SiteLink ENABLED for multi-VPC TGW + Site-to-Site hybrid reachability
resource "aws_dx_transit_virtual_interface" "nyc_tgw_sitelink_vif" {
  connection_id  = var.nyc_dx_connection_id
  dx_gateway_id  = aws_dx_gateway.global_wan.id
  name           = "tvif-nyc-tgw-sitelink"
  vlan           = 210
  address_family = "ipv4"
  bgp_asn        = 65101
  bgp_auth_key   = var.nyc_bgp_auth_key
  amazon_address = "169.254.210.1/30"
  customer_address = "169.254.210.2/30"
  mtu            = 8500

  sitelink_enabled = true

  tags = {
    Site    = "NYC-DC1"
    Purpose = "TGW-Plus-SiteLink"
  }
}

output "dx_gateway_id" {
  value = aws_dx_gateway.global_wan.id
}

output "sitelink_vifs" {
  value = {
    nyc_private = aws_dx_private_virtual_interface.nyc_sitelink_vif.id
    fra_private = aws_dx_private_virtual_interface.fra_sitelink_vif.id
    nyc_transit = aws_dx_transit_virtual_interface.nyc_tgw_sitelink_vif.id
  }
}
