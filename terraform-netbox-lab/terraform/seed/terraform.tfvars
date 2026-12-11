# Pure made-up lab fixtures (RFC 5737 documentation IP space & .lab.invalid DNS only).
# No real credentials, no customer data, no public IPs.

site = {
  name        = "Branch-Lab-01"
  slug        = "branch-lab-01"
  status      = "active"
  description = "Simulated branch site for NetBox + Terraform lab"
}

vlans = {
  mgmt = {
    vid         = 10
    name        = "branch-mgmt"
    status      = "active"
    description = "Branch management VLAN"
  }
  users = {
    vid         = 20
    name        = "branch-users"
    status      = "active"
    description = "Branch user access VLAN"
  }
}

prefixes = {
  mgmt = {
    prefix      = "192.0.2.0/24"
    status      = "active"
    vlan_key    = "mgmt"
    description = "Branch management subnet"
  }
  users = {
    prefix      = "198.51.100.0/24"
    status      = "active"
    vlan_key    = "users"
    description = "Branch user subnet"
  }
}

router = {
  manufacturer_name = "LabNet"
  device_type_model = "LabRouter-1000"
  device_type_slug  = "labrouter-1000"
  role_name         = "branch-router"
  role_color_hex    = "1e88e5"
  device_name       = "br01-rtr-01"
  status            = "active"
  interfaces = {
    gi0_0 = {
      name        = "GigabitEthernet0/0"
      type        = "1000base-t"
      description = "Management interface - VLAN 10"
    }
    gi0_1 = {
      name        = "GigabitEthernet0/1"
      type        = "1000base-t"
      description = "User LAN gateway - VLAN 20"
    }
  }
}

ip_addresses = {
  rtr_mgmt = {
    ip_address    = "192.0.2.1/24"
    status        = "active"
    dns_name      = "br01-rtr-01.mgmt.lab.invalid"
    description   = "Router management gateway"
    interface_key = "gi0_0"
    is_primary    = true
  }
  sw_mgmt = {
    ip_address  = "192.0.2.10/24"
    status      = "active"
    dns_name    = "br01-sw-01.mgmt.lab.invalid"
    description = "Branch access switch management"
  }
  ap_mgmt = {
    ip_address  = "192.0.2.20/24"
    status      = "active"
    dns_name    = "br01-ap-01.mgmt.lab.invalid"
    description = "Branch wireless AP management"
  }
  rtr_users = {
    ip_address    = "198.51.100.1/24"
    status        = "active"
    dns_name      = "gw.users.lab.invalid"
    description   = "Branch user VLAN gateway"
    interface_key = "gi0_1"
  }
  printer_users = {
    ip_address  = "198.51.100.10/24"
    status      = "active"
    dns_name    = "br01-printer-01.users.lab.invalid"
    description = "Branch lab printer"
  }
}
