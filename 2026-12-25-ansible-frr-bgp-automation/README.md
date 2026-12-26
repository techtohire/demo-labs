# Automated BGP Peering and Pre/Post Validation with Ansible and FRR

An ephemeral four-router FRRouting lab driven by Ansible and Jinja2 templates. Four FRR router containers (r1 to r4) are wired with point-to-point veth links, and the lab host acts as the Ansible control node that renders and applies each router's configuration. The design lives in one YAML file, `group_vars/all.yml`. Ansible renders each router's `frr.conf`, check mode shows the proposed diff before anything changes, and a Python validation suite checks the baseline before deployment and the BGP control plane and data plane after deployment.

## Topology

| Router | Role | ASN | Loopback |
|---|---|---|---|
| r1 | Enterprise edge | 65001 | 1.1.1.1/32 |
| r2 | Provider edge | 65002 | 2.2.2.2/32 |
| r3 | Provider edge | 65002 | 3.3.3.3/32 |
| r4 | Upstream network | 65003 | 4.4.4.4/32 |

Point-to-point links, each a veth pair between two containers:

| Link | Subnet | Session |
|---|---|---|
| r1 eth-r2 to r2 eth-r1 | 10.12.0.0/30 | eBGP |
| r1 eth-r3 to r3 eth-r1 | 10.13.0.0/30 | eBGP |
| r2 eth-r3 to r3 eth-r2 | 10.23.0.0/30 | iBGP |
| r2 eth-r4 to r4 eth-r2 | 10.24.0.0/30 | eBGP |
| r3 eth-r4 to r4 eth-r3 | 10.34.0.0/30 | eBGP |

r1 sets weight 200 on routes learned from r2, so the steady-state path from r1 to the r4 loopback goes through r2. If the r2 to r4 link fails, r2 learns 4.4.4.4/32 over iBGP from r3 (next-hop-self) and traffic from r1 continues through r2 and r3.

## Requirements

- WSL 2 with Ubuntu 24.04 (or any Linux host) with Docker Engine and Docker Compose v2
- Ansible core with the `template` module (Jinja2)
- Python 3 with PyYAML
- The image `quay.io/frrouting/frr:10.7.1` (pulled on first start)

The containers start with `network_mode: none`. `scripts/lab_up.sh` creates the veth pairs from a short-lived privileged helper container that shares the host namespaces, then moves each end into a router. No host sudo is required.

The lab host doubles as the Ansible control node. Ansible runs there and reaches each FRR router with `docker exec`, so the inventory uses the local connection.

## Run the lab

Run everything from this folder. On WSL the Windows drive is world writable, so Ansible ignores `ansible.cfg`; pass the inventory explicitly or export `ANSIBLE_CONFIG=$PWD/ansible.cfg`.

```bash
export ANSIBLE_CONFIG=$PWD/ansible.cfg

# 1. Start four FRR routers and wire the links
./scripts/lab_up.sh

# 2. Baseline: loopbacks and interface addresses, no BGP
ansible-playbook -i inventory.yml baseline.yml

# 3. Pre-deployment validation (expect 26/26 PASS)
ansible-playbook -i inventory.yml validate.yml -e validation_mode=pre

# 4. Preview the BGP configuration without changing anything
ansible-playbook -i inventory.yml site.yml --check --diff

# 5. Deploy the BGP configuration
ansible-playbook -i inventory.yml site.yml

# 6. Verify neighbors and routes
docker exec frr-bgp-r1 vtysh -c 'show bgp summary'
docker exec frr-bgp-r1 vtysh -c 'show ip bgp'
docker exec frr-bgp-r1 vtysh -c 'show ip route'
docker exec frr-bgp-r1 ip route
docker exec frr-bgp-r1 ping -c 3 -I 1.1.1.1 4.4.4.4

# 7. Post-deployment validation (expect 61/61 PASS)
ansible-playbook -i inventory.yml validate.yml -e validation_mode=post

# 8. Idempotency: a second check-mode run reports changed=0
ansible-playbook -i inventory.yml site.yml --check --diff
```

## Failure scenario

```bash
# Shut the r2 side of the r2 to r4 link
docker exec frr-bgp-r2 ip link set eth-r4 down
sleep 8
docker exec frr-bgp-r2 vtysh -c 'show bgp summary'
docker exec frr-bgp-r2 vtysh -c 'show ip route 4.4.4.4/32'
docker exec frr-bgp-r1 ping -c 3 -I 1.1.1.1 4.4.4.4

# Validation detects the down link and the two Active sessions (4 FAIL)
python3 tests/validate.py --mode post --vars group_vars/all.yml

# Restore and confirm
docker exec frr-bgp-r2 ip link set eth-r4 up
sleep 15
python3 tests/validate.py --mode post --vars group_vars/all.yml
```

## Files

| Path | Purpose |
|---|---|
| `docker-compose.yml` | Four FRR 10.7.1 routers, project `ansible-frr-bgp` |
| `scripts/lab_up.sh` | Start routers and wire the veth links |
| `scripts/lab_down.sh` | Delete every lab container and network |
| `inventory.yml` | Router group `frr` mapped to container names |
| `group_vars/all.yml` | Source of truth: ASNs, loopbacks, interfaces, neighbors |
| `templates/baseline.conf.j2` | Interfaces and loopbacks only |
| `templates/frr.conf.j2` | Full BGP configuration |
| `baseline.yml`, `site.yml` | Baseline and BGP deployment playbooks |
| `validate.yml` | Runs the validation suite in `pre` or `post` mode |
| `tests/validate.py` | Validation checks driven by `group_vars/all.yml` |

## Troubleshooting

- `show bgp summary`: neighbor state. `Active` or `Connect` means the TCP session is not forming; check the link and addresses.
- `show bgp neighbors`: remote AS, capabilities and last reset reason.
- `show ip bgp`: received paths and the best path marker `>`.
- `show ip route`: routes selected by zebra.
- `ip route`: the Linux kernel FIB that forwards packets.
- `ansible-playbook -i inventory.yml site.yml --check --diff`: shows manual drift from the template.

## Cleanup

```bash
./scripts/lab_down.sh
docker ps -a --filter name=frr-bgp
docker network ls
docker volume ls --filter name=ansible-frr-bgp
```

The lab creates no named volumes. Generated files under `configs/` are runtime state and are not part of the repository.

## Upstream projects

- FRRouting: https://github.com/FRRouting/frr
- Ansible: https://github.com/ansible/ansible
