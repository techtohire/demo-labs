# NetBox Source of Truth + Jinja2 + NAPALM Drift Detection & Rollback Lab

A hands-on, closed-loop network automation lab proving how **NetBox** acts as the authoritative **Source of Truth (SoT)** driving **Jinja2** configuration rendering and **NAPALM** atomic commits over **Arista EOS eAPI** — plus automatic detection and remediation of out-of-band manual CLI drift.

- **Upstream GitHub Projects:**
  - NetBox: https://github.com/netbox-community/netbox
  - NAPALM: https://github.com/napalm-automation/napalm
  - Jinja2: https://github.com/pallets/jinja
- **Category:** Network Automation (Source of Truth, Drift Detection & Rollback)
- **NOS / Platform:** Arista cEOS-lab `4.37.0F` (`eAPI` HTTP/JSON-RPC) + NetBox 4.5 + Postgres 16 + Redis 7
- **Video & Channel Resources:**
  - Website: https://www.techtohire.com (Consulting services available — submit a request at https://www.techtohire.com/about)
  - Udemy Hands-On Classes: https://www.udemy.com/user/ccai/

---

## Topology & Addressing

| Node | Image / Role | Interface | IP / Prefix | Notes |
| --- | --- | --- | --- | --- |
| `NetBox-SoT` | `netboxcommunity/netbox:latest` (`:8010`) | `eth0` | `127.0.0.1:8010` | Authoritative DCIM & IPAM Source of Truth (Light Theme) |
| `Arista-Edge-1` | `ceos:4.37.0F` (AS `65301`, eAPI `:80`) | `Ethernet1` | `10.60.0.1/30` | eBGP uplink to `Arista-Edge-2` |
| `Arista-Edge-1` | `ceos:4.37.0F` | `Ethernet2` | `10.60.10.1/24` | LAN segment toward `Host-1` |
| `Arista-Edge-1` | `ceos:4.37.0F` | `Loopback10` | `10.60.100.1/32` | **Provisioned live from NetBox** (`NETBOX-MANAGED-SERVICE-VIP`) |
| `Arista-Edge-2` | `ceos:4.37.0F` (AS `65302`) | `Ethernet1` | `10.60.0.2/30` | eBGP peer receiving `10.60.100.1/32` |
| `Arista-Edge-2` | `ceos:4.37.0F` | `Ethernet2` | `10.60.20.1/24` | Remote client segment toward `Host-2` |
| `Host-1` | `alpine:latest` | `eth1` | `10.60.10.10/24` | Local host behind `Arista-Edge-1` |
| `Host-2` | `alpine:latest` | `eth1` | `10.60.20.10/24` | Remote verification host proving VIP reachability |

---

## Replication Steps

### 1. Start NetBox & Deploy Arista cEOS Fabric
1. Start NetBox 4.5 (Postgres 16 + Redis 7 + NetBox on `http://127.0.0.1:8010`) with `API_TOKEN_PEPPER_1`, `SUPERUSER_API_KEY`, and `SUPERUSER_API_TOKEN`.
2. Deploy the Arista cEOS Containerlab fabric:
   ```bash
   sudo containerlab deploy -t configs/topology.clab.yml --reconfigure
   ```
3. Install Python dependencies (`pynetbox`, `jinja2`, `napalm`, `pyeapi`):
   ```bash
   python3 -m venv .venv && .venv/bin/pip install pynetbox jinja2 napalm pyeapi
   ```

### 2. Run the Closed-Loop Workflow
Set environment variables (never hardcode real production credentials):
```bash
export NETBOX_URL=http://127.0.0.1:8010
export NETBOX_TOKEN=<your-netbox-token>
export ROUTER_HOST=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' clab-ag-netbox-napalm-arista-edge-1)
```

1. **Baseline Proof:** `Host-2` pings `10.60.100.1` -> 100% unreachable (`Loopback10` does not exist yet).
2. **Edit Intent in NetBox:** Create `Loopback10` (`NETBOX-MANAGED-SERVICE-VIP`) with IP `10.60.100.1/32` under `Arista-Edge-1`.
3. **Dry-Run Diff (`--check`):**
   ```bash
   python3 scripts/sot_sync.py --device Arista-Edge-1 --check --show-rendered
   ```
4. **Atomic Commit & Operational Verification (`--apply`):**
   ```bash
   python3 scripts/sot_sync.py --device Arista-Edge-1 --apply
   ```
5. **Data-Plane Proof:** Verify `show ip route bgp` on `Arista-Edge-2` learns `10.60.100.1/32` and `Host-2` pings `10.60.100.1` with `0%` packet loss.
6. **Inject Manual CLI Drift & Catch It:** Configure `description MANUAL-HOTFIX-DRIFT` and `shutdown` on `Loopback10` directly on `Arista-Edge-1`, watch `Host-2` pings fail, and watch `sot_sync.py --check` exit with code `2` showing the exact diff.
7. **Automated Rollback (`--reconcile`):**
   ```bash
   python3 scripts/sot_sync.py --device Arista-Edge-1 --reconcile
   python3 scripts/sot_sync.py --device Arista-Edge-1 --check
   ```
   Confirm `Host-2` ping recovers to `0%` packet loss and `--check` returns exit code `0` (`IN_SYNC`).

---

## Automated Verification & Cleanup
Run `python3 scripts/verify.py` (see `captures/verify-output.txt` for real lab run output). Clean up when finished:
```bash
sudo containerlab destroy -t configs/topology.clab.yml --cleanup
```
