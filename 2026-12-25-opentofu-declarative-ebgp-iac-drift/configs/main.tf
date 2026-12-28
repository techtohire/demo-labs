# OpenTofu v1.13.13 Declarative eBGP Fabric Configuration (100% Air-Gapped Core terraform_data)
terraform {
  required_version = ">= 1.6.0"
}

locals {
  routers = {
    "router-a" = {
      mgmt_ip     = "10.30.10.11"
      router_id   = "10.30.101.1"
      local_asn   = 65301
      peer_ip     = "192.168.30.2"
      peer_asn    = 65302
      advertise   = "10.30.101.1/32"
      description = "Managed-by-OpenTofu-v1.13-eBGP-Peer-B"
    }
    "router-b" = {
      mgmt_ip     = "10.30.10.12"
      router_id   = "10.30.102.1"
      local_asn   = 65302
      peer_ip     = "192.168.30.1"
      peer_asn    = 65301
      advertise   = "10.30.102.1/32"
      description = "Managed-by-OpenTofu-v1.13-eBGP-Peer-A"
    }
  }
}

resource "terraform_data" "ebgp_router" {
  for_each = local.routers

  input = {
    mgmt_ip     = each.value.mgmt_ip
    router_id   = each.value.router_id
    local_asn   = each.value.local_asn
    peer_ip     = each.value.peer_ip
    peer_asn    = each.value.peer_asn
    advertise   = each.value.advertise
    description = each.value.description
  }

  provisioner "local-exec" {
    command = <<-EOT
      curl -fsS -X PUT -H 'Content-Type: application/json' \
        -d '${jsonencode(each.value)}' \
        http://${each.value.mgmt_ip}:8400/api/v1/bgp
    EOT
  }
}

output "managed_ebgp_fabric" {
  description = "Declarative eBGP fabric topology managed by OpenTofu"
  value = {
    for k, r in terraform_data.ebgp_router : k => {
      mgmt_ip   = r.output.mgmt_ip
      local_asn = r.output.local_asn
      peer_ip   = r.output.peer_ip
      advertise = r.output.advertise
    }
  }
}
