# NetOps CI/CD & Pre-Change Verification Practice Lab

This folder contains runnable practice artifacts from the **Network Technician** lesson on **NetOps CI/CD & Pre-Change Verification with Batfish, Containerlab & GitHub Actions**.

## Contents
- `clab/topology.clab.yml` — 4-node FRRouting (`frrouting/frr:v10.0.1`) leaf-spine digital twin topology for Containerlab.
- `configs/baseline/` — Production-grade baseline configs for `spine1`, `spine2`, `leaf1`, and `leaf2` (eBGP AS 65001–65102, outbound prefix-lists denying `0.0.0.0/0`, and least-privilege `ACL-MGMT-IN` permitting SSH only from `10.99.0.0/24`).
- `configs/candidate-broken/leaf1.cfg` — Intentionally flawed Pull Request config containing 3 classic outage bugs (wrong `remote-as 65099`, `0.0.0.0/0` outbound leak, and `permit tcp any any eq 22`).
- `batfish/verify_network.py` — Pybatfish live verification gate + zero-dependency offline deterministic verifier (`--self-test`).
- `.github/workflows/netops-prechange-gate.yml` — Two-stage GitHub Actions workflow running Batfish static analysis followed by an ephemeral Containerlab FRR digital-twin smoke test.
- `run-prechange-checks.sh` — One-command local verification runner.

## Quick Local Practice (No Docker Required)
```bash
chmod +x run-prechange-checks.sh
./run-prechange-checks.sh
```

## Optional Live Batfish & Containerlab Practice (On a Lab Docker Host)
```bash
# 1. Start Batfish All-in-One and run live Pybatfish assertions
docker run -d --name batfish -p 9997:9997 -p 9996:9996 batfish/allinone:latest
python3 batfish/verify_network.py --batfish-host 127.0.0.1 --snapshot-dir configs/baseline
docker rm -f batfish

# 2. Deploy the Containerlab FRR digital twin and clean up immediately after
sudo containerlab deploy -t clab/topology.clab.yml
docker exec clab-netops-leaf-spine-twin-leaf1 vtysh -c "show bgp ipv4 unicast summary"
sudo containerlab destroy -t clab/topology.clab.yml --cleanup
```
