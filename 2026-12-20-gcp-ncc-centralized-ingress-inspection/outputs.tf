output "external_vip" {
  description = "Regional external IP of the External Passthrough NLB front door. Test with: curl http://<vip>/ and curl http://<vip>:8080/"
  value       = google_compute_address.external_vip.address
}

output "ingress_settings" {
  description = "Effective ingress return-path and HA settings."
  value = {
    ingress_return_mode         = var.ingress_return_mode
    ha_mode                     = var.ha_mode
    nva_advertised_prefixes     = local.advertised_prefixes
    nva1_med                    = local.nva1_med
    nva2_med                    = local.nva2_med
    external_nlb_active_standby = local.nlb_active_standby
    session_sync_enabled        = local.ecmp
    spoke_default_route_removed = local.no_snat
    psc_google_apis_enabled     = local.psc_enabled
    psc_private_dns_enabled     = local.dns_enabled
    spoke_bypass_routes         = [for k, v in local.bypass_ranges_a : v]
    published_services          = local.published_services
    trust_vpc_routing_mode      = google_compute_network.trust.routing_mode
  }
}

output "ncc_hub" {
  description = "NCC Star hub name."
  value       = google_network_connectivity_hub.star.name
}

output "nva_1" {
  value = {
    name       = google_compute_instance.nva1.name
    zone       = google_compute_instance.nva1.zone
    untrust_ip = var.nva1_untrust_ip
    trust_ip   = var.nva1_trust_ip
    sync_ip    = local.ecmp ? var.nva1_sync_ip : null
    asn        = var.nva1_asn
    med        = local.nva1_med
  }
}

output "nva_2" {
  value = {
    name       = google_compute_instance.nva2.name
    zone       = google_compute_instance.nva2.zone
    untrust_ip = var.nva2_untrust_ip
    trust_ip   = var.nva2_trust_ip
    sync_ip    = local.ecmp ? var.nva2_sync_ip : null
    asn        = var.nva2_asn
    med        = local.nva2_med
  }
}

output "web_a" {
  value = {
    name    = google_compute_instance.vm_a.name
    zone    = google_compute_instance.vm_a.zone
    ip      = var.vm_a_ip
    project = var.project_a_id
  }
}

output "web_b" {
  value = {
    name    = google_compute_instance.vm_b.name
    zone    = google_compute_instance.vm_b.zone
    ip      = var.vm_b_ip
    project = var.project_b_id
  }
}

output "psc_google_apis_endpoints" {
  description = "PSC for Google APIs endpoint IPs (Pattern 2 only)."
  value = {
    vpc_a = local.psc_enabled ? google_compute_global_address.psc_a[0].address : null
    vpc_b = local.psc_enabled ? google_compute_global_address.psc_b[0].address : null
  }
}

output "verification_commands" {
  description = "Commands to verify the front door, BGP, spoke routes, Google API reachability and failover."
  value       = <<-EOT
    VIP=${google_compute_address.external_vip.address}
    curl -m 10 http://$VIP/
    curl -m 10 http://$VIP:8080/
    gcloud compute backend-services get-health ${google_compute_region_backend_service.external.name} --region ${var.region_hub} --project ${var.hub_project_id}
    gcloud compute routers get-status ${google_compute_router.trust.name} --region ${var.region_hub} --project ${var.hub_project_id}
    gcloud compute routes list --project ${var.project_a_id} --filter="network:vpc-a"
    gcloud compute routes list --project ${var.project_b_id} --filter="network:vpc-b"
    gcloud compute ssh nva-1 --zone ${var.zone_nva1} --project ${var.hub_project_id} --tunnel-through-iap -- sudo iptables -t nat -S
    gcloud compute ssh nva-1 --zone ${var.zone_nva1} --project ${var.hub_project_id} --tunnel-through-iap -- sudo vtysh -c "show ip bgp"
    gcloud compute ssh nva-1 --zone ${var.zone_nva1} --project ${var.hub_project_id} --tunnel-through-iap -- sudo conntrack -L
    gcloud compute ssh web-a --zone ${var.zone_vm_a} --project ${var.project_a_id} --tunnel-through-iap -- curl -m 10 -s https://storage.googleapis.com/generate_204 -o /dev/null -w "%%{http_code}\n"
    gcloud compute ssh nva-1 --zone ${var.zone_nva1} --project ${var.hub_project_id} --tunnel-through-iap -- sudo systemctl stop nva-health
  EOT
}
