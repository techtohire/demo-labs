provider "vyos" {
  url  = var.vyos_endpoint
  key  = var.vyos_api_key
  save = true
}
