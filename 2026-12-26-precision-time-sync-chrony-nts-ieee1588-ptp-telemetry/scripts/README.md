# Precision Time Synchronization Lab: Chrony NTS & IEEE 1588 PTP

Validated Linux configuration files, offline BMCA + 4-timestamp offset simulator, and 4-layer CLI playbook accompanying the Network Technician **Precision Time Synchronization Deep Dive** lesson.

## Included Files
- `chrony/chrony-nts-hardened.conf` — RFC 8915 Network Time Security (NTS) authenticated Chrony config with NIC hardware timestamping, boot-only `makestep`, and anti-amplification `deny all`.
- `ptp/ptp4l-boundary-clock.conf` — Production `linuxptp` `ptp4l` IEEE 1588v2 hardware-timestamped Boundary/Subordinate Clock configuration.
- `time_sync_auditor.py` — Offline auditor + IEEE 1588 4-timestamp offset/asymmetry calculator & BMCA Grandmaster election simulator (`5/5` self-tests).
- `triage-timesync.sh` — 4-layer `ethtool -T`, `chronyc authdata`, `pmc`, and Prometheus `node_timex_*` triage script.

## Quick Verification (Runs Offline)
```bash
bash scripts/triage-timesync.sh
```
