job "web-service" {
  datacenters = ["dc1"]
  type        = "service"

  group "web" {
    count = 1

    network {
      port "http" {}
    }

    update {
      max_parallel     = 1
      min_healthy_time = "5s"
      healthy_deadline = "2m"
      auto_revert      = true
    }

    restart {
      attempts = 3
      interval = "5m"
      delay    = "5s"
      mode     = "fail"
    }

    task "http-app" {
      driver = "raw_exec"

      config {
        command = "/usr/bin/python3"
        args    = ["-u", "/opt/nomad-demo/web_service.py"]
      }

      env {
        APP_VERSION = "v1"
      }

      resources {
        cpu    = 100
        memory = 64
      }
    }
  }
}
