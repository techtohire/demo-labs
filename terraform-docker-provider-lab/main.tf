provider "docker" {
  host = "unix:///var/run/docker.sock"
}

resource "docker_network" "lab" {
  name     = "${var.project_prefix}-net"
  driver   = "bridge"
  internal = true

  ipam_config {
    subnet  = var.network_subnet
    gateway = var.network_gateway
  }

  labels {
    label = "managed_by"
    value = "terraform"
  }

  labels {
    label = "lab"
    value = var.project_prefix
  }
}

resource "docker_volume" "data" {
  name = "${var.project_prefix}-redis-data"

  labels {
    label = "managed_by"
    value = "terraform"
  }

  labels {
    label = "lab"
    value = var.project_prefix
  }

  labels {
    label = "app.tier"
    value = "data"
  }
}

resource "docker_image" "web" {
  name         = var.web_image
  keep_locally = true
}

resource "docker_image" "data" {
  name         = var.data_image
  keep_locally = true
}

resource "docker_container" "data" {
  name     = "${var.project_prefix}-data"
  image    = docker_image.data.image_id
  must_run = true
  restart  = "unless-stopped"
  command  = ["redis-server", "--appendonly", "yes"]

  networks_advanced {
    name         = docker_network.lab.name
    ipv4_address = var.data_ip
    aliases      = ["data", "redis"]
  }

  volumes {
    volume_name    = docker_volume.data.name
    container_path = "/data"
  }

  env = [
    "APP_ENV=${var.app_env}",
    "APP_TIER=data",
    "REDIS_APPENDONLY=yes",
    "LAB_NETWORK=${docker_network.lab.name}",
  ]

  labels {
    label = "managed_by"
    value = "terraform"
  }

  labels {
    label = "lab"
    value = var.project_prefix
  }

  labels {
    label = "app.tier"
    value = "data"
  }

  labels {
    label = "app.volume"
    value = docker_volume.data.name
  }
}

resource "docker_container" "web" {
  name     = "${var.project_prefix}-web"
  image    = docker_image.web.image_id
  must_run = true
  restart  = "unless-stopped"

  networks_advanced {
    name         = docker_network.lab.name
    ipv4_address = var.web_ip
    aliases      = ["web", "nginx"]
  }

  upload {
    file    = "/usr/share/nginx/html/index.html"
    content = <<-EOF
      <!DOCTYPE html>
      <html lang="en">
      <head>
        <meta charset="utf-8">
        <title>Terraform Docker Provider Lab</title>
      </head>
      <body>
        <h1>Terraform Docker Provider Lab</h1>
        <p>Environment: ${var.app_env}</p>
        <p>Web tier: ${var.project_prefix}-web (${var.web_ip})</p>
        <p>Data tier: ${docker_container.data.name} (${var.data_ip}:6379)</p>
      </body>
      </html>
    EOF
  }

  env = [
    "APP_ENV=${var.app_env}",
    "APP_TIER=web",
    "DATA_TIER_HOST=${docker_container.data.name}",
    "DATA_TIER_IP=${var.data_ip}",
    "DATA_TIER_PORT=6379",
  ]

  labels {
    label = "managed_by"
    value = "terraform"
  }

  labels {
    label = "lab"
    value = var.project_prefix
  }

  labels {
    label = "app.tier"
    value = "web"
  }

  labels {
    label = "app.data_host"
    value = docker_container.data.name
  }

  labels {
    label = "app.data_port"
    value = "6379"
  }
}
