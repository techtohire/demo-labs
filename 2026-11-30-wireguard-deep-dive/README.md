# WireGuard Site-to-Site Docker Lab

Companion hands-on lab for the lesson **WireGuard Deep Dive: Cryptokey Routing, the Noise Handshake, and Site-to-Site Tunnels**.

## Topology

```text
+------------------+       lan_a (10.10.1.0/24)       +------------------+
|      client      | -------------------------------- |      site-a      |
|   10.10.1.10     |                      10.10.1.2   |  wg0 10.200.0.1  |
+------------------+                                  |  wan 172.24.0.10 |
                                                      +------------------+
                                                               ||
                                                  WireGuard UDP/51820 tunnel
                                                  over wan_underlay (172.24.0.0/24)
                                                               ||
                                                      +------------------+
                                                      |      site-b      |
                                                      |  wan 172.24.0.20 |
                                                      |  wg0 10.200.0.2  |
                                                      |  svc 10.10.2.20  |
                                                      |  HTTP :8080      |
                                                      +------------------+
```

- **`client` (`10.10.1.10`)** sits behind `site-a` on `lan_a` (`10.10.1.0/24`) and has no direct route to `10.10.2.0/24`.
- **`site-a`** and **`site-b`** form a Layer 3 WireGuard tunnel (`wg0`) over the `wan_underlay` Docker network (`172.24.0.0/24`, UDP port `51820`).
- **`site-b`** hosts a reachable service address (`10.10.2.20`) with a lightweight HTTP responder on port `8080`, reachable from `client` **only** through `wg0`.

## Safety & Key Handling

- **Zero published host ports**: `docker-compose.yml` contains no `ports:` entries — not even UDP 51820. All traffic stays strictly on isolated, `internal: true` Docker bridge networks using private RFC 1918 addressing (`10.10.1.0/24`, `172.24.0.0/24`, `10.10.2.0/24`, `10.200.0.0/24`).
- **Fresh throwaway keys**: `./setup.sh` generates fresh Curve25519 key pairs and an optional preshared key locally into `generated/` (git-ignored) at runtime. The template files in `templates/` contain obvious placeholders only. **No key in this repository grants access to anything real.**

## Kernel WireGuard vs. Userspace Fallback

This lab uses the official **Linux kernel WireGuard module** (`ip link add dev wg0 type wireguard`) with `wireguard-tools` (`wg` and `wg-quick`) inside containers granted `NET_ADMIN`.

If your Docker host kernel does not include the `wireguard` kernel module (for example, older custom kernels), you can run a documented userspace implementation such as `wireguard-go` inside the containers; `wg-quick` automatically uses `WG_QUICK_USERSPACE_IMPLEMENTATION=wireguard-go` when the kernel module is unavailable. On standard modern Linux kernels (5.6+), kernel WireGuard works out of the box — as verified in this lab.

## Quick Start

```bash
# 1. Build image, generate fresh throwaway keys, start containers, bring up wg0
./setup.sh

# 2. Run automated positive, handshake, counter, and negative (tunnel-down) tests
./tests/run-tests.sh

# 3. Inspect live WireGuard state manually
docker exec wg-lab-site-a wg show
docker exec wg-lab-site-a wg show wg0 latest-handshakes
docker exec wg-lab-site-a wg show wg0 transfer

# 4. Tear down containers, networks, and generated throwaway keys
./teardown.sh
```

## Troubleshooting Drills to Try

1. **Test Cryptokey Routing outbound/inbound filtering**: inspect `docker exec wg-lab-site-a ip route` and `docker exec wg-lab-site-a wg show` to see how `AllowedIPs` maps both OS routes and peer encryption/source validation.
2. **Capture encrypted UDP packets on the underlay**:
   ```bash
   docker exec wg-lab-site-a tcpdump -ni eth1 udp port 51820 -c 6
   ```
3. **Verify tunnel-only path**: run `docker exec wg-lab-site-a wg-quick down wg0` and confirm `docker exec wg-lab-client ping -c 2 10.10.2.20` fails until `wg-quick up wg0` restores it.
