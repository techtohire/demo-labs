# HashiCorp Consul v2.1.1 Server Configuration (Control Plane: 10.26.10.10)
datacenter = "gns3-dc1"
node_name  = "consul-server-1"
data_dir   = "/var/lib/consul"

server           = true
bootstrap_expect = 1

bind_addr   = "10.26.10.10"
client_addr = "0.0.0.0"

ports {
  http = 8500
  dns  = 8600
}

dns_config {
  allow_stale    = false
  service_ttl {
    "*" = "0s"
  }
}

ui_config {
  enabled = true
}
