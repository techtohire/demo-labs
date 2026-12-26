# Practice Scripts — Zeek & Suricata Dual-Engine Network Threat Hunting

Runnable Suricata signatures, Zeek policy script, and Python C2 beacon-hunting analyzer matching the **Network Technician** deep-dive video.

## Contents
- `suricata/local.rules`: Custom IDS/IPS signatures for suspicious HTTP C2 POST beacons, long-label DNS tunneling, and internal SMB lateral movement.
- `zeek/detect-c2-beacons.zeek`: Zeek policy script raising Notices on direct-IP TLS connections (missing SNI) and long-lived outbound sessions.
- `hunt_beacons.py`: Python statistical threat-hunting script analyzing Zeek JSON `conn.log` inter-arrival times (CV < 0.15) to expose periodic C2 beacons.

## Quick Self-Test
```bash
python3 hunt_beacons.py --self-test
```

## Learn More
- Udemy Classes: https://www.udemy.com/user/ccai/
- Hands-On Architecture Help: https://www.techtohire.com/about
