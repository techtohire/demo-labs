# HashiCorp Nomad single-node isolated lab configuration
# Strictly bound to loopback (127.0.0.1) — never expose unhardened Nomad to a LAN or public network.

datacenter = "lab-dc1"
data_dir   = "/opt/nomad/data"

bind_addr = "127.0.0.1"

addresses {
  http = "127.0.0.1"
  rpc  = "127.0.0.1"
  serf = "127.0.0.1"
}

advertise {
  http = "127.0.0.1:4646"
  rpc  = "127.0.0.1:4647"
  serf = "127.0.0.1:4648"
}

server {
  enabled          = true
  bootstrap_expect = 1
}

client {
  enabled = true
}

acl {
  enabled = true
}

ui {
  enabled = true

  label {
    text             = "Isolated Loopback Lab"
    background_color = "#1d4ed8"
    text_color       = "#ffffff"
  }
}

plugin "raw_exec" {
  config {
    enabled = true
  }
}
