output "ncc_hub" {
  description = "NCC Star hub name."
  value       = google_network_connectivity_hub.star.name
}

output "pinning" {
  description = "Effective route pinning settings applied to the NVAs."
  value = {
    strategy                     = var.pinning_strategy
    bgp_best_path_selection_mode = var.bgp_best_path_selection_mode
    nva_central_advertises       = local.primary_prefixes
    nva_central_med              = var.primary_med
    nva_east_advertises          = local.backup_prefixes
    nva_east_med                 = local.backup_med
    nva_east_as_path_prepends    = local.backup_prepend
  }
}

output "nva_central" {
  value = {
    name = google_compute_instance.nva_central.name
    zone = google_compute_instance.nva_central.zone
    ip   = var.nva_central_ip
    asn  = var.nva_central_asn
  }
}

output "nva_east" {
  value = {
    name = google_compute_instance.nva_east.name
    zone = google_compute_instance.nva_east.zone
    ip   = var.nva_east_ip
    asn  = var.nva_east_asn
  }
}

output "workload_vm_a" {
  value = {
    name    = google_compute_instance.vm_a.name
    zone    = google_compute_instance.vm_a.zone
    ip      = var.vm_a_ip
    project = var.project_a_id
  }
}

output "workload_vm_c" {
  value = {
    name    = google_compute_instance.vm_c.name
    zone    = google_compute_instance.vm_c.zone
    ip      = var.vm_c_ip
    project = var.project_c_id
  }
}

output "verification_commands" {
  description = "Commands to verify BGP sessions, learned routes and symmetric no-SNAT inspection."
  value       = <<-EOT
    gcloud compute routers get-status ${google_compute_router.a.name} --region ${var.region_a} --project ${var.hub_project_id}
    gcloud compute routers get-status ${google_compute_router.b.name} --region ${var.region_b} --project ${var.hub_project_id}
    gcloud compute routes list --project ${var.project_a_id} --filter="network:${google_compute_network.spoke_a.name}"
    gcloud compute routes list --project ${var.project_c_id} --filter="network:${google_compute_network.spoke_c.name}"
    gcloud compute ssh nva-central --zone ${var.zone_a} --project ${var.hub_project_id} --tunnel-through-iap -- sudo vtysh -c "show ip bgp"
    gcloud compute ssh nva-east --zone ${var.zone_b} --project ${var.hub_project_id} --tunnel-through-iap -- sudo vtysh -c "show ip bgp"
    gcloud compute ssh nva-central --zone ${var.zone_a} --project ${var.hub_project_id} --tunnel-through-iap -- sudo tcpdump -ni any -l "tcp port 443 or icmp"
    gcloud compute ssh workload-vm-a --zone ${var.zone_a} --project ${var.project_a_id} --tunnel-through-iap -- curl -m 5 http://${var.vm_c_ip}:443/
  EOT
}

