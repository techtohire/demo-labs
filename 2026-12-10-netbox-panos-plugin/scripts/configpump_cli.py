#!/usr/bin/env python3
"""Drive NetBox Panorama ConfigPump pull/status/push jobs and PAN-OS pending-change/drift tests.

Usage:
  configpump_cli.py status           - Print current ConfigPump diff counters for fw-edge-01
  configpump_cli.py show-template    - Print the complete panos-vsys1-xml Jinja2 ConfigTemplate
  configpump_cli.py sync-context     - Compile NetBox Security models into ConfigContext & validate XML
  configpump_cli.py show-diff        - Print unified normalized XML diff (live firewall vs NetBox)
  configpump_cli.py pull             - Run ConfigPump live Pull from fw-edge-01 + update Monaco diff
  configpump_cli.py push             - Run ConfigPump live Lock -> Upload -> Partial-XPath Load -> Commit -> Re-Pull
  configpump_cli.py inject-pending   - Create an UNCOMMITTED manual edit on fw-edge-01 (tests ConfigPump lock guard!)
  configpump_cli.py revert-pending   - Revert uncommitted candidate changes on fw-edge-01
  configpump_cli.py render-xml       - Print rendered PAN-OS XML from NetBox ConfigTemplate
"""
from __future__ import annotations

import os
import ssl
import subprocess
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

COMPOSE_DIR = os.path.expanduser("~/netbox-panos-lab/docker")
SYNC_SCRIPT = os.path.expanduser("~/netbox-panos-lab/scripts/sync_security_to_context.py")
HOST = os.environ.get("PANOS_HOSTNAME", "192.0.2.50")
API_KEY = os.environ.get("PANOS_API_KEY", "")
CTX = ssl._create_unverified_context()


def run_nb_shell(code: str) -> int:
    env = os.environ.copy()
    p = subprocess.run(
        [
            "docker", "compose", "exec", "-T", "netbox",
            "/opt/netbox/venv/bin/python", "-W", "ignore",
            "/opt/netbox/netbox/manage.py", "shell", "--no-imports",
        ],
        cwd=COMPOSE_DIR,
        input=code,
        capture_output=True,
        text=True,
        env=env,
    )
    for line in (p.stdout or "").splitlines():
        if "loaded config" in line or "objects imported automatically" in line:
            continue
        print(line)
    if p.returncode != 0 and p.stderr:
        for line in p.stderr.splitlines():
            if "UserWarning" in line or "FutureWarning" in line or "warnings.warn(" in line:
                continue
            print(line, file=sys.stderr)
    return p.returncode


def xml_api(params: dict[str, str]) -> ET.Element:
    p = dict(params)
    p["key"] = API_KEY
    data = urllib.parse.urlencode(p).encode("utf-8")
    req = urllib.request.Request(f"https://{HOST}/api/", data=data, method="POST")
    with urllib.request.urlopen(req, context=CTX, timeout=60) as resp:
        raw = resp.read().decode("utf-8")
    root = ET.fromstring(raw)
    if root.attrib.get("status") != "success":
        raise RuntimeError(f"PAN-OS API error: {raw[:400]}")
    return root


def cmd_status() -> None:
    code = """
from dcim.models import Device
from netbox_panorama_configpump_plugin.device_config_sync_status.models import DeviceConfigSyncStatus
fw = Device.objects.get(name="fw-edge-01")
st = DeviceConfigSyncStatus.objects.get(device=fw)
st.save()
print("=== NetBox Panorama ConfigPump Sync Status ===")
print(f"  Device         : {st.device.name}")
print(f"  Connection     : {st.connection.name} -> {st.connection.connection_template.panorama_url}")
print(f"  Render Valid   : {st.config_render_ok}")
print(f"  XPath Targets  : {len(st.get_xpath_entries())}")
print(f"  Diff Summary   : +{st.lines_added} added / -{st.lines_removed} removed / ~{st.lines_changed} changed")
print(f"  Last Pull      : {st.last_pull}")
print(f"  Last Push      : {st.last_push}")
"""
    sys.exit(run_nb_shell(code))


def cmd_show_template() -> None:
    code = """
from extras.models import ConfigTemplate
tpl = ConfigTemplate.objects.get(name="panos-vsys1-xml")
print(f"=== NetBox ConfigTemplate: {tpl.name} ===")
print(tpl.template_code)
"""
    sys.exit(run_nb_shell(code))


def cmd_sync_context() -> None:
    with open(SYNC_SCRIPT, encoding="utf-8") as f:
        code = f.read()
    sys.exit(run_nb_shell(code))


def cmd_show_diff() -> None:
    code = """
import difflib
from dcim.models import Device
from netbox_panorama_configpump_plugin.device_config_sync_status.models import DeviceConfigSyncStatus
from netbox_panorama_configpump_plugin.utils.helpers import normalize_xml
fw = Device.objects.get(name="fw-edge-01")
st = DeviceConfigSyncStatus.objects.get(device=fw)
curr, _ = normalize_xml(st.panorama_configuration or "")
want, _ = normalize_xml(st.get_rendered_configuration() or "")
diff = list(difflib.unified_diff(
    curr.splitlines(), want.splitlines(),
    fromfile="fw-edge-01 (running)", tofile="netbox (desired)",
    lineterm="", n=2
))
if not diff:
    print("ZERO DIFF: fw-edge-01 running XML matches NetBox desired XML 100%!")
else:
    print("\\n".join(diff[:80]))
    if len(diff) > 80:
        print(f"... ({len(diff) - 80} more diff lines — view full side-by-side in NetBox Monaco Diff)")
"""
    sys.exit(run_nb_shell(code))


def cmd_render() -> None:
    code = """
from dcim.models import Device
from netbox_panorama_configpump_plugin.device_config_sync_status.models import DeviceConfigSyncStatus
fw = Device.objects.get(name="fw-edge-01")
st = DeviceConfigSyncStatus.objects.get(device=fw)
print(st.get_rendered_configuration())
"""
    sys.exit(run_nb_shell(code))


def cmd_pull() -> None:
    code = """
import sys
from django.utils import timezone
from dcim.models import Device
from netbox_panorama_configpump_plugin.device_config_sync_status.models import DeviceConfigSyncStatus
from netbox_panorama_configpump_plugin.device_config_sync_status.panorama import PanoramaLogger

fw = Device.objects.get(name="fw-edge-01")
st = DeviceConfigSyncStatus.objects.get(device=fw)
logger = PanoramaLogger()
print("Running NetBox Panorama ConfigPump PULL from fw-edge-01...")
ok = st.pull(logger)
for e in logger.to_sanitized_dict():
    print(f"  [{e['status']}] {e['call_type']} (HTTP {e['http_status_code']}): {e['response'][:140]}")
st.refresh_from_db()
if ok:
    st.last_pull = timezone.now()
    st.save()
print(f"PULL RESULT: ok={ok} | Diff: +{st.lines_added} added / -{st.lines_removed} removed / ~{st.lines_changed} changed")
sys.exit(0 if ok else 1)
"""
    sys.exit(run_nb_shell(code))


def cmd_push() -> None:
    code = """
import sys
from django.utils import timezone
from dcim.models import Device
from netbox_panorama_configpump_plugin.device_config_sync_status.models import DeviceConfigSyncStatus
from netbox_panorama_configpump_plugin.device_config_sync_status.panorama import PanoramaLogger

fw = Device.objects.get(name="fw-edge-01")
st = DeviceConfigSyncStatus.objects.get(device=fw)
logger = PanoramaLogger()
print("Running NetBox Panorama ConfigPump PUSH (lock -> upload -> partial-load -> commit -> re-pull)...")
ok = st.push(logger)
last_pending = None
for e in logger.to_sanitized_dict():
    msg = e["response"][:140]
    if e["status"] == "PENDING":
        if msg == last_pending:
            continue
        last_pending = msg
    else:
        last_pending = None
    print(f"  [{e['status']}] {e['call_type']} (HTTP {e['http_status_code']}): {msg}")
st.refresh_from_db()
if ok:
    now = timezone.now()
    st.last_push = now
    st.last_pull = now
    st.save()
print(f"PUSH RESULT: ok={ok} | Diff: +{st.lines_added} added / -{st.lines_removed} removed / ~{st.lines_changed} changed")
sys.exit(0 if ok else 1)
"""
    sys.exit(run_nb_shell(code))


def cmd_inject_pending() -> None:
    print("Creating an UNCOMMITTED manual edit directly on fw-edge-01 (no commit)...")
    xml_api(
        {
            "type": "config",
            "action": "set",
            "xpath": "/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']/address",
            "element": "<entry name='uncommitted-manual-temp'><ip-netmask>198.51.100.99/32</ip-netmask><description>Uncommitted admin edit</description></entry>",
        }
    )
    print("Uncommitted manual address 'uncommitted-manual-temp' staged in candidate config.")


def cmd_revert_pending() -> None:
    print("Reverting uncommitted candidate config on fw-edge-01 back to running config...")
    xml_api({"type": "op", "cmd": "<revert><config></config></revert>"})
    print("Candidate configuration reverted cleanly.")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    dispatch = {
        "status": cmd_status,
        "show-template": cmd_show_template,
        "sync-context": cmd_sync_context,
        "show-diff": cmd_show_diff,
        "render-xml": cmd_render,
        "pull": cmd_pull,
        "push": cmd_push,
        "inject-pending": cmd_inject_pending,
        "revert-pending": cmd_revert_pending,
    }
    if cmd not in dispatch:
        print(f"Unknown command: {cmd}", file=sys.stderr)
        sys.exit(2)
    dispatch[cmd]()


if __name__ == "__main__":
    main()
