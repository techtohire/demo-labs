# Least-privilege HCL policy for NetOps App Workload
path "pki/issue/netops-role" {
  capabilities = ["create", "update"]
}

path "transit/encrypt/netops-bgp-key" {
  capabilities = ["update"]
}

path "transit/decrypt/netops-bgp-key" {
  capabilities = ["update"]
}

# Explicitly deny admin secret namespace
path "secret/data/admin-root-keys" {
  capabilities = ["deny"]
}
