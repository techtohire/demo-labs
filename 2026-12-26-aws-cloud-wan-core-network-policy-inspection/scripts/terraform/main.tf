# AWS Cloud WAN Global Network, Core Network & Declarative Service Insertion Policy
resource "aws_networkmanager_global_network" "enterprise" {
  description = "Enterprise Global WAN Backbone (Network Technician Deep Dive)"
  tags = {
    Name      = "gn-enterprise-prod"
    ManagedBy = "Terraform"
  }
}

resource "aws_networkmanager_core_network" "global_core" {
  global_network_id  = aws_networkmanager_global_network.enterprise.id
  description        = "Multi-region AWS Cloud WAN Core with NFG Centralized Inspection"
  create_base_policy = false

  tags = {
    Name = "cwan-core-global"
  }
}

resource "aws_networkmanager_core_network_policy_attachment" "live_policy" {
  core_network_id = aws_networkmanager_core_network.global_core.id
  policy_document = file("${path.module}/../policy/core-network-policy.json")
}

output "core_network_id" {
  description = "Provisioned AWS Cloud WAN Core Network ID"
  value       = aws_networkmanager_core_network.global_core.id
}
