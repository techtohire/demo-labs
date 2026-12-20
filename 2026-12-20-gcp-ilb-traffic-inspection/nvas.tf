# ---------------------------------------------------------------------------
# Multi-NIC Firewall NVA Pair (Debian acting as a stateful firewall / router)
#   NVA-1: nic0 10.0.2.11 (Untrust / Internet)  nic1 10.0.1.11 (Trust / Private)  [nic2 10.0.3.11 Sync]
#   NVA-2: nic0 10.0.2.12 (Untrust / Internet)  nic1 10.0.1.12 (Trust / Private)  [nic2 10.0.3.12 Sync]
#
# nic0 is on Untrust so the primary NIC holds the default route to the Internet.
# can_ip_forward = true is mandatory and immutable after creation.
# ---------------------------------------------------------------------------
resource "google_compute_instance" "nva1" {
  name           = "nva-1"
  zone           = var.zone_nva1
  machine_type   = var.nva_machine_type
  can_ip_forward = true
  tags           = ["nva", "iap-ssh"]

  boot_disk {
    initialize_params {
      image = var.vm_image
    }
  }

  # nic0 - Hub Untrust VPC (Internet-facing)
  network_interface {
    subnetwork = google_compute_subnetwork.untrust.id
    network_ip = var.nva1_untrust_ip
  }

  # nic1 - Hub Trust VPC (Private spokes & Trust ILB)
  network_interface {
    subnetwork = google_compute_subnetwork.trust.id
    network_ip = var.nva1_trust_ip
  }

  # nic2 - Optional Hub Sync VPC (Stateful HA session sync)
  dynamic "network_interface" {
    for_each = var.enable_sync_vpc ? [1] : []
    content {
      subnetwork = google_compute_subnetwork.sync[0].id
      network_ip = var.nva1_sync_ip
    }
  }

  metadata_startup_script = templatefile("${path.module}/templates/nva_startup.sh.tftpl", {
    nva_name          = "nva-1"
    untrust_ip        = var.nva1_untrust_ip
    trust_ip          = var.nva1_trust_ip
    spoke_a_cidr      = var.spoke_a_cidr
    spoke_b_cidr      = var.spoke_b_cidr
    vm_a_ip           = var.vm_a_ip
    ext_lb_ip         = google_compute_address.untrust_ext_lb.address
    health_check_port = var.health_check_port
    stateful          = var.stateful_inspection
    enable_trust_snat = var.enable_trust_snat
    denied_tcp_ports  = var.denied_tcp_ports
  })

  depends_on = [google_compute_router_nat.untrust]
}

resource "google_compute_instance" "nva2" {
  name           = "nva-2"
  zone           = var.zone_nva2
  machine_type   = var.nva_machine_type
  can_ip_forward = true
  tags           = ["nva", "iap-ssh"]

  boot_disk {
    initialize_params {
      image = var.vm_image
    }
  }

  # nic0 - Hub Untrust VPC (Internet-facing)
  network_interface {
    subnetwork = google_compute_subnetwork.untrust.id
    network_ip = var.nva2_untrust_ip
  }

  # nic1 - Hub Trust VPC (Private spokes & Trust ILB)
  network_interface {
    subnetwork = google_compute_subnetwork.trust.id
    network_ip = var.nva2_trust_ip
  }

  # nic2 - Optional Hub Sync VPC (Stateful HA session sync)
  dynamic "network_interface" {
    for_each = var.enable_sync_vpc ? [1] : []
    content {
      subnetwork = google_compute_subnetwork.sync[0].id
      network_ip = var.nva2_sync_ip
    }
  }

  metadata_startup_script = templatefile("${path.module}/templates/nva_startup.sh.tftpl", {
    nva_name          = "nva-2"
    untrust_ip        = var.nva2_untrust_ip
    trust_ip          = var.nva2_trust_ip
    spoke_a_cidr      = var.spoke_a_cidr
    spoke_b_cidr      = var.spoke_b_cidr
    vm_a_ip           = var.vm_a_ip
    ext_lb_ip         = google_compute_address.untrust_ext_lb.address
    health_check_port = var.health_check_port
    stateful          = var.stateful_inspection
    enable_trust_snat = var.enable_trust_snat
    denied_tcp_ports  = var.denied_tcp_ports
  })

  depends_on = [google_compute_router_nat.untrust]
}
