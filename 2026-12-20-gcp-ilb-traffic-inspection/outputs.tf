output "forward_ilb" {
  description = "Forward ILB (Trust side) used as next hop for Spoke A -> Spoke B."
  value = {
    name                = google_compute_forwarding_rule.forward.name
    ip                  = google_compute_forwarding_rule.forward.ip_address
    network             = google_compute_network.trust.name
    allow_global_access = google_compute_forwarding_rule.forward.allow_global_access
    ha_mode             = var.nva_ha_mode
    primary_backend     = "nva-1 nic0 ${var.nva1_trust_ip}"
    secondary_backend   = "nva-2 nic0 ${var.nva2_trust_ip} (${var.nva_ha_mode == "active_standby" ? "failover" : "active"})"
  }
}

output "return_ilb" {
  description = "Return ILB (Untrust side) used as next hop for Spoke B -> Spoke A."
  value = {
    name                = google_compute_forwarding_rule.return.name
    ip                  = google_compute_forwarding_rule.return.ip_address
    network             = google_compute_network.untrust.name
    allow_global_access = google_compute_forwarding_rule.return.allow_global_access
    ha_mode             = var.nva_ha_mode
    primary_backend     = "nva-1 nic1 ${var.nva1_untrust_ip}"
    secondary_backend   = "nva-2 nic1 ${var.nva2_untrust_ip} (${var.nva_ha_mode == "active_standby" ? "failover" : "active"})"
  }
}

output "custom_routes" {
  description = "ILB next-hop routes created in the hub and exported to the spokes by peering."
  value = {
    (google_compute_route.trust_to_spoke_b.name)   = "${google_compute_route.trust_to_spoke_b.dest_range} -> ${var.forward_ilb_ip} (hub-trust-vpc, imported by spoke-a-vpc)"
    (google_compute_route.untrust_to_spoke_a.name) = "${google_compute_route.untrust_to_spoke_a.dest_range} -> ${var.return_ilb_ip} (hub-untrust-vpc, imported by spoke-b-vpc)"
  }
}

output "nva_1" {
  value = {
    name         = google_compute_instance.nva1.name
    zone         = google_compute_instance.nva1.zone
    nic0_trust   = var.nva1_trust_ip
    nic1_untrust = var.nva1_untrust_ip
  }
}

output "nva_2" {
  value = {
    name         = google_compute_instance.nva2.name
    zone         = google_compute_instance.nva2.zone
    nic0_trust   = var.nva2_trust_ip
    nic1_untrust = var.nva2_untrust_ip
  }
}

output "vm_a" {
  value = {
    name = google_compute_instance.vm_a.name
    zone = google_compute_instance.vm_a.zone
    ip   = var.vm_a_ip
  }
}

output "vm_b" {
  value = {
    name = google_compute_instance.vm_b.name
    zone = google_compute_instance.vm_b.zone
    ip   = var.vm_b_ip
  }
}

output "verification_commands" {
  description = "Commands to check routes, ILB health and failover roles, symmetric inspection, policy deny and failover."
  value       = <<-EOT
    gcloud compute routes list --project ${var.project_id} --filter="network:(spoke-a-vpc OR spoke-b-vpc OR hub-trust-vpc OR hub-untrust-vpc)"
    gcloud compute backend-services get-health fw-trust-ilb-backend --region ${var.region} --project ${var.project_id}
    gcloud compute backend-services get-health fw-untrust-ilb-backend --region ${var.region} --project ${var.project_id}
    gcloud compute ssh nva-1 --zone ${var.zone_nva1} --project ${var.project_id} --tunnel-through-iap -- sudo tcpdump -ni any -l "tcp port 443 or tcp port 3389 or icmp"
    gcloud compute ssh nva-2 --zone ${var.zone_nva2} --project ${var.project_id} --tunnel-through-iap -- sudo tcpdump -ni any -l "tcp port 443 or tcp port 3389 or icmp"
    gcloud compute ssh vm-b --zone ${local.zone_vm_b} --project ${var.project_id} --tunnel-through-iap -- sudo tcpdump -ni any -l "tcp port 443 or icmp"
    gcloud compute ssh vm-a --zone ${local.zone_vm_a} --project ${var.project_id} --tunnel-through-iap -- curl -m 5 http://${var.vm_b_ip}:443/
    gcloud compute ssh vm-a --zone ${local.zone_vm_a} --project ${var.project_id} --tunnel-through-iap -- curl -m 5 http://${var.vm_b_ip}:3389/
    gcloud compute ssh vm-b --zone ${local.zone_vm_b} --project ${var.project_id} --tunnel-through-iap -- curl -m 5 http://${var.vm_a_ip}:443/
    gcloud compute ssh nva-1 --zone ${var.zone_nva1} --project ${var.project_id} --tunnel-through-iap -- sudo systemctl stop nva-health
  EOT
}
