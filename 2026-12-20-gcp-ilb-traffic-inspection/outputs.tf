output "trust_ilb_ip" {
  description = "Trust Internal Passthrough NLB VIP (all private VPC-to-VPC traffic & default egress/return)."
  value       = google_compute_forwarding_rule.trust_ilb.ip_address
}

output "untrust_ext_nlb_ip" {
  description = "Untrust External Passthrough NLB public IP (Internet ingress to Spoke A VM-A)."
  value       = google_compute_address.untrust_ext_lb.address
}

output "nva_ips" {
  description = "NVA Untrust (nic0), Trust (nic1), and optional Sync (nic2) internal IPs."
  value = {
    nva1 = {
      untrust_nic0 = var.nva1_untrust_ip
      trust_nic1   = var.nva1_trust_ip
      sync_nic2    = var.enable_sync_vpc ? var.nva1_sync_ip : null
    }
    nva2 = {
      untrust_nic0 = var.nva2_untrust_ip
      trust_nic1   = var.nva2_trust_ip
      sync_nic2    = var.enable_sync_vpc ? var.nva2_sync_ip : null
    }
  }
}

output "nva_ha_summary" {
  description = "Active HA and symmetry configuration."
  value = {
    nva_ha_mode         = var.nva_ha_mode
    enable_trust_snat   = var.enable_trust_snat
    enable_sync_vpc     = var.enable_sync_vpc
    stateful_inspection = var.stateful_inspection
  }
}

output "verification_commands" {
  description = "Commands to test east-west Trust ILB inspection, Internet egress, Internet ingress, and failover."
  value       = <<-EOT
    # 1. Check backend health on both load balancers
    gcloud compute backend-services get-health fw-trust-ilb-backend --region ${var.region} --project ${var.project_id}
    gcloud compute backend-services get-health fw-untrust-ext-nlb-backend --region ${var.region} --project ${var.project_id}

    # 2. East-West (Spoke A -> Trust ILB 10.0.1.50 -> NVA nic1 hairpin -> Spoke B): TCP 443 allowed, TCP 3389 denied
    gcloud compute ssh vm-a --zone ${local.zone_vm_a} --project ${var.project_id} --tunnel-through-iap -- curl -m 5 http://${var.vm_b_ip}:443/
    gcloud compute ssh vm-a --zone ${local.zone_vm_a} --project ${var.project_id} --tunnel-through-iap -- curl -m 5 http://${var.vm_b_ip}:3389/

    # 3. North-South Internet Egress (Spoke A -> Trust ILB -> NVA nic1->nic0 -> Untrust Cloud NAT -> Internet)
    gcloud compute ssh vm-a --zone ${local.zone_vm_a} --project ${var.project_id} --tunnel-through-iap -- curl -m 5 https://ifconfig.me/

    # 4. North-South Internet Ingress (Internet -> External Passthrough NLB -> NVA nic0->nic1 -> VM-A; return via 0.0.0.0/0 -> Trust ILB)
    curl -m 5 http://${google_compute_address.untrust_ext_lb.address}/

    # 5. Simulate NVA-1 failure (drains NVA-1 from both Trust ILB and Untrust External NLB; fails over to NVA-2)
    gcloud compute ssh nva-1 --zone ${var.zone_nva1} --project ${var.project_id} --tunnel-through-iap -- sudo systemctl stop nva-health
  EOT
}
