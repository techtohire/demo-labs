# Portainer Community Edition (CE) Web GUI Hands-On Lab

Hands-on lab for network technicians demonstrating **Portainer Community Edition (`portainer/portainer-ce:lts`)** inside an isolated Ubuntu 24.04 LTS Linux VM with official Docker Engine, hardened localhost-only HTTPS binding (`127.0.0.1:9443`), modern first-boot `setup_token=` onboarding, and a full GUI walkthrough.

## Verified Lab Versions

- **Host OS (isolated VM):** Ubuntu 24.04.5 LTS (Linux `6.8.0-147-generic`, Hyper-V Gen 2 VM)
- **Docker Engine:** `29.10.1` (`build c48360f`, installed from official Docker apt repository; no snap)
- **Docker Compose:** `v5.8.1`
- **Portainer Image:** `portainer/portainer-ce:lts`
- **Resolved Portainer CE Version:** `2.45.4` (`sha256:18616fff2998f8ca0e8ebe7f028658ae1682859cf43f212f81a849c1093ad639`)
- **Demo Workload Image:** `nginx:alpine` (`nginx/1.31.10`)

## Security Boundaries

1. **Docker Socket Privilege:** Mounting `/var/run/docker.sock` grants Portainer root-equivalent control over the Docker host. Keep this lab inside an isolated VM.
2. **Loopback-Only Binding:** The `docker-compose.yml` publishes **`127.0.0.1:9443:9443`** only. Port `8000` (Edge agent tunnel) and legacy unencrypted HTTP port `9000` are intentionally omitted.
3. **Self-Signed TLS Certificate:** On first start, Portainer generates a self-signed TLS certificate for port `9443`. Your browser's self-signed certificate warning is expected unless you supply your own certificate.
4. **Setup Token & 5-Minute Timeout:** Starting with Portainer `2.43` / `2.39.4`, fresh instances require a one-time `setup_token=` printed in `docker logs portainer`. Complete first-admin setup within **5 minutes** or Portainer locks down until you run `docker restart portainer`.
5. **Password Hygiene:** First administrator passwords must be **at least 12 characters**. Keep lab passwords in local secret storage only—never commit passwords or tokens to Git. For scripted non-interactive setups, use the official `--admin-password-file` flag rather than publishing `--no-setup-token` as a default.

## Prerequisites (Inside Your Isolated Ubuntu 24.04 LTS VM)

Install official Docker Engine from Docker's apt repository (do not use `snap install docker`):

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"
```

Log out and back in so group membership takes effect.

## Quick Start

1. **Start Portainer CE bound strictly to `127.0.0.1:9443`:**
   ```bash
   docker compose up -d
   ```

2. **Verify versions, loopback binding, and API status:**
   ```bash
   chmod +x verify.sh cleanup.sh
   ./verify.sh
   ```

3. **Retrieve the one-time first-boot setup token (within 5 minutes):**
   ```bash
   docker logs portainer 2>&1 | grep -E 'setup_token='
   ```
   *(If more than 5 minutes pass before you finish setup, run `docker restart portainer` to reset the 5-minute timer and generate a fresh token.)*

4. **Complete first-boot setup in your browser:**
   - Open `https://127.0.0.1:9443` (or use an SSH local port forward to the VM's `127.0.0.1:9443`) and accept the expected self-signed certificate warning.
   - Create the `admin` user with a **12+ character** password and paste your `setup_token`.
   - On **Set up Edge Compute**, leave Edge Compute disabled and click **Skip**.
   - On **Quick Setup**, click **Get Started** on the automatically detected **local** Docker environment.

5. **Hands-On GUI Walkthrough:**
   - **Home & Dashboard:** Verify `local - Standalone 29.10.1` on `/var/run/docker.sock`.
   - **Containers:** Inspect `portainer` mounts (`/var/run/docker.sock` and `portainer_data`).
   - **Images & Volumes:** Review cached images and persistent volume mount points.
   - **Networks:** Create an isolated bridge network `lab-bridge` (`172.30.0.0/24`, gateway `172.30.0.1`).
   - **Deploy a Container:** Deploy `lab-nginx` (`nginx:alpine`) mapped strictly to `127.0.0.1:8088` -> `80/tcp` on `lab-bridge`.
   - **Verify & Observe:** Run `curl -sI http://127.0.0.1:8088` inside the VM (`HTTP/1.1 200 OK`), then view live access logs under **Containers -> lab-nginx -> Logs** and real-time graphs under **Stats**.

## Cleanup and Stop Steps

Stop and remove the demo container and custom network in the GUI or run:

```bash
./cleanup.sh
```

To remove the Portainer container and its persistent `portainer_data` volume completely:

```bash
docker compose down -v
```

Finally, stop your isolated lab VM and leave it powered off when finished.

## Official Documentation References

- [Install Portainer CE with Docker on Linux](https://docs.portainer.io/start/install-ce/server/docker/linux)
- [Portainer Initial Setup](https://docs.portainer.io/start/install-ce/server/setup)
- [Setup Token FAQ](https://docs.portainer.io/faqs/installing/setup-token)
- [Requirements and Prerequisites](https://docs.portainer.io/start/requirements-and-prerequisites)
- [Fix: Your Portainer instance has timed out for security purposes](https://docs.portainer.io/faqs/installing/your-portainer-instance-has-timed-out-for-security-purposes-error-fix)
