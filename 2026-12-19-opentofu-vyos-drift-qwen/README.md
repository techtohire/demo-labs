# OpenTofu for VyOS + Drift CI + Local Qwen4-35B-A3B Advisor

**Video:** [YouTube](https://youtu.be/Lnbw_0OjP6U)

End-to-end declarative network Infrastructure as Code lab built on **GNS3 2.2.63** with two real **KVM VyOS rolling (`2026.12.15-0019-rolling`)** routers, **OpenTofu v1.9.0** (`foltik/vyos` v0.3.4) over strict TLS, a SQLite-backed **Drift CI runner**, a local **Qwen4-35B-A3B Plan Impact Advisor**, an independent **46-check Deterministic Judge**, and a **light-theme Web Dashboard** on `127.0.0.1:8086`.

Every BGP session, TLS handshake, out-of-band CLI edit, `tofu plan` diff, Qwen impact analysis, and `tofu apply` remediation runs live against real VyOS routers—no simulators or mocked responses.

## Architecture

```text
                    +---------------------+
                    |   nat0 (virbr0)     |
                    |  192.168.122.1/24   |
                    +----------+----------+
                               |
                    +----------+----------+
                    |       mgmt-sw       |
                    +----+-----------+----+
                         |           |
           eth0: .101/24 |           | eth0: .102/24
      +------------------+--+     +--+------------------+
      |     vyos-edge       |     |     vyos-peer       |
      |   VyOS AS 65001     |     |   VyOS AS 65002     |
      |   lo: 10.255.0.1/32 |     |   lo: 10.255.0.2/32 |
      |   dum0: 203.0.113.1 |     |   dum0: 198.51.100.1|
      |   eth1: 10.10.12.1  +-----+   eth1: 10.10.12.2  |
      |   HTTPS API (TLS)   |eBGP |   Advertises:       |
      +----------+----------+     |   198.51.100.0/24   |
                 |                |   10.255.0.2/32     |
                 | Strict TLS     +---------------------+
                 | (Lab CA + IP SAN)
                 v
      +-------------------------------------------------+
      | OpenTofu v1.9.0 (foltik/vyos v0.3.4) + Drift CI |
      |  - scripts/drift_ci.py (tofu plan exit 0 / 2)   |
      |  - data/drift_ci.db (SQLite run history)        |
      |  - client/qwen_advisor.py (Qwen4-35B-A3B JSON)  |
      |  - tests/judge.py (46/46 deterministic checks)  |
      |  - web/dashboard.py (http://127.0.0.1:8086)     |
      +-------------------------------------------------+
```

## Managed OpenTofu Resources (`tofu/main.tf`)

1. `vyos_config_block_tree.edge_dummy_dum0` — `interfaces dummy dum0` (`203.0.113.1/24`)
2. `vyos_config_block_tree.prefix_list_peer_in` — `policy prefix-list PL-PEER-IN` (rule 10 permit `198.51.100.0/24`, rule 20 permit `10.255.0.2/32`)
3. `vyos_config_block_tree.bgp_as65001` — `protocols bgp` (AS 65001, router-id `10.255.0.1`, neighbor `10.10.12.2` AS 65002 with inbound `PL-PEER-IN`)
4. `vyos_config_block_tree.partner_static_route` — `protocols static route 192.0.2.0/24` (`next-hop 10.10.12.2`)

## Observed Results (Live Run)

- **Baseline Check**: `tofu plan -detailed-exitcode` → `exit code 0`, `drifted_count=0`, eBGP `10.10.12.2` Established with **2** prefixes (`10.255.0.2/32`, `198.51.100.0/24`).
- **Out-of-Band CLI Drift (`scripts/inject_drift.py`)**: Modifying `PL-PEER-IN` rule 10 to `198.51.0.0/16` (missing `le 24`), flipping rule 20 to `deny`, and editing `dum0` + static route descriptions caused live eBGP prefixes to drop **2 → 0** (total peer route blackout) and `tofu plan -detailed-exitcode` to return **`exit code 2`** across **3** drifted resources (4 keys).
- **Local Qwen4-35B-A3B Impact Advisor (`client/qwen_advisor.py`)**: 3/3 deterministic runs (`temperature=0`, thinking disabled) returned `risk_level: HIGH` and `recommended_action: REMEDIATE_WITH_TOFU_APPLY` in `11.21s`, `11.03s`, and `10.97s`, citing exact drifted resources, `198.51.0.0/16`, `198.51.100.0/24`, `10.255.0.2/32`, and AS 65002.
- **Independent Deterministic Judge (`tests/judge.py`)**: **46/46 checks passed**, including **6/6 negative corruption tests** caught.
- **Remediation (`scripts/drift_ci.py remediate`)**: `tofu apply -auto-approve -parallelism=1` + soft inbound BGP reset restored `exit code 0`, `drifted_count=0`, and **2** live eBGP prefixes.

## Real-World Engineering Notes

1. **VyOS 1.5 rolling REST API**: Configuring API keys alone returns `404 Not Found` on `/retrieve` until you commit `set service https api rest`.
2. **`foltik/vyos` v0.3.4 TLS**: The provider `cert` attribute returns `Error: TODO: Use trusted self signed certificate`. Create a local Lab CA + IP-SAN certificate (`IP:192.168.122.101`), load it into VyOS PKI (`set pki ca` / `set pki certificate`), and export `SSL_CERT_FILE=certs/ca.crt`.
3. **Commit Locking & Tag Nodes**: Run `tofu` with `-parallelism=1` to avoid VyOS commit lock contention, and note `vyos_config_block_tree` removes drifted leaf keys rather than unmanaged sibling tag nodes.
4. **GNS3 Interface Labels**: `scripts/deploy_gns3_topology.py` sets `show_interface_labels: true` on the project so link port names render clearly on the canvas.

## Quick Start

```bash
cp .env.example .env && chmod 600 .env   # fill in your local LLM endpoint + key
python3 scripts/deploy_gns3_topology.py  # deploy 2 real VyOS routers in GNS3
cd tofu && SSL_CERT_FILE=../certs/ca.crt TF_VAR_vyos_api_key="<key>" tofu init && tofu apply -parallelism=1
python3 tests/judge.py                   # run full 46-check live verification loop
python3 web/dashboard.py                 # open http://127.0.0.1:8086
```
