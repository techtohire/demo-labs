output "ncc_hub" {
  description = "NCC Star hub name."
  value       = google_network_connectivity_hub.star.name
}

output "ha_mode" {
  description = "Effective HA settings applied to the NVA pair."
  value = {
    ha_mode                = var.ha_mode
    advertised_prefixes    = local.advertised_prefixes
    nva1_med               = local.nva1_med
    nva2_med               = local.nva2_med
    session_sync_enabled   = local.enable_sync
    separate_nic_vpcs      = var.separate_nic_vpcs
    bfd_enabled            = var.enable_bfd
    inspection_vpc_routing = google_compute_network.inspection.routing_mode
  }
}

output "nva_1" {
  value = {
    name    = google_compute_instance.nva1.name
    zone    = google_compute_instance.nva1.zone
    data_ip = var.nva1_data_ip
    mgmt_ip = var.separate_nic_vpcs ? var.nva1_mgmt_ip : null
    sync_ip = var.separate_nic_vpcs ? var.nva1_sync_ip : null
    asn     = var.nva1_asn
    med     = local.nva1_med
  }
}

output "nva_2" {
  value = {
    name    = google_compute_instance.nva2.name
    zone    = google_compute_instance.nva2.zone
    data_ip = var.nva2_data_ip
    mgmt_ip = var.separate_nic_vpcs ? var.nva2_mgmt_ip : null
    sync_ip = var.separate_nic_vpcs ? var.nva2_sync_ip : null
    asn     = var.nva2_asn
    med     = local.nva2_med
  }
}

output "vm_a" {
  value = {
    name    = google_compute_instance.vm_a.name
    zone    = google_compute_instance.vm_a.zone
    ip      = var.vm_a_ip
    project = var.project_a_id
  }
}

output "vm_b" {
  value = {
    name    = google_compute_instance.vm_b.name
    zone    = google_compute_instance.vm_b.zone
    ip      = var.vm_b_ip
    project = var.project_b_id
  }
}

output "verification_commands" {
  description = "Commands to verify BGP sessions, learned routes and symmetric no-SNAT inspection."
  value       = <<-EOT
    gcloud compute routers get-status ${google_compute_router.inspection.name} --region ${var.region_hub} --project ${var.hub_project_id}
    gcloud compute routes list --project ${var.project_a_id} --filter="network:vpc-a"
    gcloud compute routes list --project ${var.project_b_id} --filter="network:vpc-b"
    gcloud compute ssh nva-1 --zone ${var.zone_nva1} --project ${var.hub_project_id} --tunnel-through-iap -- sudo vtysh -c "show ip bgp"
    gcloud compute ssh nva-2 --zone ${var.zone_nva2} --project ${var.hub_project_id} --tunnel-through-iap -- sudo vtysh -c "show ip bgp"
    gcloud compute ssh nva-1 --zone ${var.zone_nva1} --project ${var.hub_project_id} --tunnel-through-iap -- sudo tcpdump -ni any -l "icmp or tcp port 80"
    gcloud compute ssh nva-2 --zone ${var.zone_nva2} --project ${var.hub_project_id} --tunnel-through-iap -- sudo tcpdump -ni any -l "icmp or tcp port 80"
    gcloud compute ssh vm-b --zone ${var.zone_vm_b} --project ${var.project_b_id} --tunnel-through-iap -- sudo tcpdump -ni any -l "icmp or tcp port 80"
    gcloud compute ssh vm-a --zone ${var.zone_vm_a} --project ${var.project_a_id} --tunnel-through-iap -- ping -c 4 ${var.vm_b_ip}
    gcloud compute ssh vm-a --zone ${var.zone_vm_a} --project ${var.project_a_id} --tunnel-through-iap -- curl -m 5 http://${var.vm_b_ip}/
    gcloud compute instances stop nva-1 --zone ${var.zone_nva1} --project ${var.hub_project_id}
  EOT
}
