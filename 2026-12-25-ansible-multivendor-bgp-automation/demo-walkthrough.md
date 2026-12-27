# Recording Walkthrough: Ansible Multi-Vendor 3-AS eBGP Automation Lab

## Intro CTA (Required at Beginning)
> Welcome to Network Technician! In this comprehensive hands-on Network Automation masterclass, we are building and verifying a real multi-vendor 3-AS eBGP network inside GNS3 automated completely by Ansible — the open-source automation platform with over 72,000 stars on GitHub. Before we run our first idempotent playbook across Arista cEOS and FRR routers, be sure to check out our structured hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Key Demo Sequence
1. Present the 6-node multi-vendor topology (`gns3/topology.svg`) separating OOB management (`10.97.0.0/24`) from the 3-AS eBGP chain (`AS 65100` ↔ `AS 65200` ↔ `AS 65300`).
2. Walk through `configs/inventory.ini`, `configs/group_vars_all.yml`, `configs/frr.conf.j2`, `configs/provision.yml`, and `configs/audit_verify.yml`.
3. Run `python3 scripts/verify.py`:
   - Live `ansible-playbook provision.yml` configuring Arista `DC-CEOS1` (via eAPI `ansible.builtin.uri`) + FRR `WAN-FRR1` & `Branch-FRR2` (via SSH + Jinja2).
   - Second run proving true idempotency (`changed=0` across all 3 routers).
   - Live `ansible-playbook audit_verify.yml` verifying AS Paths (`65200 65300` & `65200 65100`) and 0% loss ping between `10.100.1.1` and `10.200.1.1`.
   - Live drift injection (`ROGUE-MANUAL-DRIFT`) caught via `--check --diff` and healed cleanly back to `changed=0`.
4. Review `captures/ansible-ebgp-3as.pcap` and `captures/ansible-drift-diff.txt`.

## Outro CTA (Required at End)
> Thank you for watching this complete Network Technician Ansible multi-vendor automation masterclass! For structured hands-on courses covering Ansible, BGP fabrics, and cloud security, check out our Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional guides and career resources. Subscribe, hit the bell, and we will see you in the next live GNS3 masterclass!
