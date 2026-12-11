"""Launcher for Row 41 Stagehand lab: starts loopback NetGate-FW 400 GUI, runs Stagehand, stops GUI."""
import pathlib
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
srv = subprocess.Popen([sys.executable, str(ROOT / "firewall_gui.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
try:
    for _ in range(30):
        try:
            with urllib.request.urlopen("http://127.0.0.1:18560/login", timeout=1) as r:
                if r.status == 200:
                    break
        except Exception:
            time.sleep(0.2)
    proc = subprocess.run(
        ["node", str(ROOT / "run_stagehand.mjs")],
        cwd=str(ROOT.parent / ".runtime"),
        text=True,
    )
    sys.exit(proc.returncode)
finally:
    srv.terminate()
    try:
        srv.wait(timeout=5)
    except Exception:
        srv.kill()
