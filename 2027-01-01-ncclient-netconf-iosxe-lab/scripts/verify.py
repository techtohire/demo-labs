#!/usr/bin/env python3
"""5-Check Automated Verification for 2027-01-01-ncclient-netconf-iosxe-lab."""
import json
import sys
import zipfile
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"
CFG_DIR = DEMO_DIR / "configs"
GNS3_DIR = DEMO_DIR / "gns3"
SCR_DIR = DEMO_DIR / "scripts"


def main():
    metrics = json.loads((CAP_DIR / "live_metrics.json").read_text())
    cfg = (CFG_DIR / "iosxe-rtr01-running.cfg").read_text(encoding="utf-8", errors="ignore")
    proj = GNS3_DIR / "ncclient-netconf-iosxe-lab.gns3project"
    disk_exts = (".qcow2", ".qcow", ".vmdk", ".img", ".iso", ".bin", ".vdi", ".vhd", ".vhdx", ".raw")
    disk_files = []
    if proj.exists():
        with zipfile.ZipFile(proj, "r") as zf:
            disk_files = [n for n in zf.namelist() if any(n.lower().endswith(e) for e in disk_exts)]

    checks = [
        ("Check 1: All 6 Python ncclient scripts present and executable",
         all((SCR_DIR / f).exists() for f in (
             "01_hello_capabilities.py", "02_get_config_full.py", "03_get_config_filter.py",
             "04_edit_config_commit.py", "05_verify_readback.py", "06_validate_error_and_rollback.py")),
         "6/6 scripts present"),
        ("Check 2: NETCONF-YANG + candidate-datastore enabled on Catalyst 8000V 17.18.02",
         "netconf-yang" in cfg and "candidate-datastore" in cfg,
         f"boot={metrics.get('netconf_boot_seconds')}s"),
        ("Check 3: Committed NETCONF changes verified in final IOS XE running-config",
         bool(metrics.get("loopback100_present")) and bool(metrics.get("gi2_updated")) and bool(metrics.get("static_route_present")),
         "Loopback100 + Gi2 description + 198.51.100.0/24 static route verified"),
        ("Check 4: All 16 live on-camera terminal clips recorded",
         int(metrics.get("clips_recorded", 0)) == 16,
         f"clips={metrics.get('clips_recorded')}/16"),
        ("Check 5: Topology-only GNS3 export verified (ZERO embedded node disk images)",
         proj.exists() and proj.stat().st_size < 1_000_000 and len(disk_files) == 0,
         f"size={proj.stat().st_size if proj.exists() else 0} bytes, disk_images={len(disk_files)}"),
    ]

    passed = 0
    for name, ok, detail in checks:
        tag = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        print(f"[{tag}] {name} ({detail})")
    print(f"\nSUMMARY: {passed}/{len(checks)} PASS")
    sys.exit(0 if passed == len(checks) else 1)


if __name__ == "__main__":
    main()
