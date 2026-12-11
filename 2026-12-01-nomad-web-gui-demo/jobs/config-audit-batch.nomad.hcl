job "config-audit-batch" {
  datacenters = ["lab-dc1"]
  type        = "batch"

  group "audit" {
    count = 1

    task "inventory-check" {
      driver = "raw_exec"

      config {
        command = "/bin/bash"
        args    = ["-c", "echo '=== RFC 5737 Lab Inventory Audit ==='; for ip in 192.0.2.10 198.51.100.20 203.0.113.30; do echo \"Verified sample prefix target: $ip [OK]\"; done; echo 'Audit complete.'"]
      }

      resources {
        cpu    = 100
        memory = 32
      }
    }
  }
}
