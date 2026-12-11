# Nginx Proxy Manager Admin Web GUI Hands-On Lab

Hands-on reverse proxy lab for network technicians using the official **Nginx Proxy Manager** Docker image (`jc21/nginx-proxy-manager:latest`, verified on **v2.17.1**) plus three lightweight `nginx:alpine` test backends bound exclusively to `127.0.0.1`.

## Official Documentation

- Product Home: https://nginxproxymanager.com/
- Official Guide: https://nginxproxymanager.com/guide/
- GitHub Repository: https://github.com/NginxProxyManager/nginx-proxy-manager

## Lab Architecture & Port Bindings

Every container port in `docker-compose.yml` is bound strictly to loopback (`127.0.0.1`) so nothing is exposed to the LAN or public internet:

| Service | Image | Loopback Port | Purpose |
| --- | --- | --- | --- |
| `npm-app` | `jc21/nginx-proxy-manager:latest` | `127.0.0.1:80` | HTTP reverse proxy & 301 redirects |
| `npm-app` | `jc21/nginx-proxy-manager:latest` | `127.0.0.1:443` | HTTPS / TLS termination & HTTP/2 |
| `npm-app` | `jc21/nginx-proxy-manager:latest` | `127.0.0.1:81` | Admin Web GUI (private management plane) |
| `npm-app` | `jc21/nginx-proxy-manager:latest` | `127.0.0.1:8088` | Layer 4 TCP Stream forwarding demo |
| `npm-app1-web` | `nginx:alpine` | `127.0.0.1:9001` | Internal portal (`app1.lab.internal /`) |
| `npm-app2-api` | `nginx:alpine` | `127.0.0.1:9002` | Protected console (`app2.lab.internal`) & `/api` |
| `npm-tcp-stream-backend` | `nginx:alpine` | `127.0.0.1:9003` | Layer 4 TCP stream target (`:8088 -> :80`) |

## Prerequisites

- Isolated Ubuntu 24.04 LTS VM (e.g., Hyper-V Generation 2 VM)
- Docker Engine + Docker Compose v2 (`docker.io`, `docker-compose-v2`)
- `curl` and `openssl` for local verification

## Quick Start

1. Start the stack:
   ```bash
   docker compose up -d
   docker compose ps
   ```
2. Verify all ports are bound only to `127.0.0.1` and the management API responds:
   ```bash
   ss -tln | grep -E ':(80|81|443|8088|9001|9002|9003) '
   curl -s http://127.0.0.1:81/api/
   ```
3. Open `http://127.0.0.1:81` in a local browser:
   - On **v2.17.1**, first boot opens a Welcome onboarding form to create your initial administrator account and password immediately (older releases seeded `admin@example.com` / `changeme` and forced rotation on first login).
   - Store your local demo password only in your local lab notes — never commit secrets to Git.
4. Generate a local self-signed test certificate for `.lab.internal` (do not request Let's Encrypt for private `.internal` names):
   ```bash
   mkdir -p certs
   openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
     -keyout certs/lab-internal.key \
     -out certs/lab-internal.crt \
     -subj "/CN=app1.lab.internal/O=TechToHire Lab/OU=Network Demo" \
     -addext "subjectAltName=DNS:app1.lab.internal,DNS:app2.lab.internal,DNS:*.lab.internal"
   ```
5. Configure the features in the Admin Web GUI:
   - **Proxy Host**: `app1.lab.internal` -> `http://app1-web:80` (enable Block Common Exploits & Websockets Support)
   - **Certificates**: Upload `certs/lab-internal.key` and `certs/lab-internal.crt` as a Custom Certificate, then attach it to `app1.lab.internal` with Force SSL and HTTP/2 Support
   - **Access Lists**: Create `Ops Team Access` (Satisfy Any OFF), add a local Basic Auth user (`netops`), and add `allow 172.16.0.0/12` and `allow 127.0.0.1/32`; attach to Proxy Host `app2.lab.internal` -> `http://app2-api:80`
   - **Custom Locations**: Edit `app1.lab.internal`, add `/api` -> `http://app2-api:80`
   - **Streams**: Incoming port `8088` (TCP) -> `tcp-stream-backend:80`
   - **Redirection Hosts**: `old.lab.internal` -> `https://app1.lab.internal` (`301`, Preserve Path ON)
6. Run the live verification script:
   ```bash
   NPM_DEMO_USER=netops NPM_DEMO_PASS='<your-local-lab-password>' bash verify_lab.sh
   ```

## Observed Lab Results (v2.17.1 on Ubuntu 24.04.5 LTS)

- `http://127.0.0.1:81/api/` returned `{"status":"OK","setup":true,"version":{"major":2,"minor":17,"revision":1}}`
- `app1.lab.internal` on port `80` returned `HTTP/1.1 301 Moved Permanently` with `Location: https://app1.lab.internal/`
- `app1.lab.internal` on port `443` returned `HTTP/2 200` with our local X.509 certificate (`CN = app1.lab.internal`)
- `app2.lab.internal` returned `HTTP/2 401` without credentials and `HTTP/2 200` with valid `netops` credentials
- `https://app1.lab.internal/` served `Internal Network Portal` (`npm-app1-web`) while `https://app1.lab.internal/api/` served `{"service":"app2-api","status":"ok","route":"/api","backend":"npm-app2-api"}` (`npm-app2-api`)
- TCP Stream `127.0.0.1:8088` returned `TCP-STREAM-BACKEND-OK: forwarded through Nginx Proxy Manager Stream on port 8088 -> tcp-stream-backend:80`
- Redirection Host `http://old.lab.internal/docs` returned `HTTP/1.1 301 Moved Permanently` with `Location: https://app1.lab.internal/docs`

## Security Notes

- Never expose Admin port `81` to the public internet. Bind it to loopback, a private management VLAN, or a VPN.
- Enable Two-Factor Auth (TOTP) under the Administrator profile menu.
- Exclude `data/`, `letsencrypt/`, and `certs/` from version control.

## Cleanup / Stop Steps

To stop the containers while preserving local state:
```bash
docker compose stop
```

To stop and remove the containers and private bridge network:
```bash
docker compose down
```

If running inside a Hyper-V VM, stop the VM cleanly from the host when finished:
```powershell
Stop-VM -Name npm-gui-demo-vm
Get-VM -Name npm-gui-demo-vm | Select-Object Name, State
```

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| NginxProxyManager/nginx-proxy-manager | https://github.com/NginxProxyManager/nginx-proxy-manager | `ed29cccd26422e5cc7118251f87d707737ba856f` | [`upstream/nginx-proxy-manager/`](upstream/nginx-proxy-manager/) |

Files over 50 MB skipped for `nginx-proxy-manager`: none.
