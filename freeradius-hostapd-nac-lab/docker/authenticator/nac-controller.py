#!/usr/bin/env python3
"""NAC Bridge Controller: binds hostapd wired 802.1X + Linux bridge MAB to FreeRADIUS."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import select
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

PORTS = ["swp1", "swp2", "swp3", "swp4"]
PORT_NUMBERS = {"swp1": 1, "swp2": 2, "swp3": 3, "swp4": 4}
ALLOWED_VLANS = {10, 20, 30}
QUARANTINE_VLAN = 999

RADIUS_SERVER = os.environ.get("RADIUS_SERVER", "172.28.0.10")
RADIUS_PORT = int(os.environ.get("RADIUS_PORT", "1812"))
RADIUS_SECRET = os.environ.get("RADIUS_SECRET", "LabRadiusSecret2026!").encode("utf-8")
MAB_GRACE_SECONDS = float(os.environ.get("MAB_GRACE_SECONDS", "4"))
NAS_IP = os.environ.get("NAS_IP", "172.28.0.20")

HOSTAPD_CTRL_DIR = "/var/run/hostapd"
STATE_FILE = "/var/run/nac-state.json"
LOG_FILE = "/var/log/nac-controller.log"

RADIUS_ACCESS_REQUEST = 1
RADIUS_ACCESS_ACCEPT = 2
RADIUS_ACCESS_REJECT = 3

MAC_RE = r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}"
CONNECTED_RE = re.compile(
    rf"AP-STA-CONNECTED\s+({MAC_RE})(?:.*?\bvlan_?id=(\d+))?", re.IGNORECASE
)
DISCONNECTED_RE = re.compile(rf"AP-STA-DISCONNECTED\s+({MAC_RE})", re.IGNORECASE)
EAP_STARTED_RE = re.compile(rf"CTRL-EVENT-EAP-STARTED(?:\s+({MAC_RE}))?", re.IGNORECASE)
EAP_FAILURE_RE = re.compile(
    rf"(?:CTRL-EVENT-EAP-FAILURE|EAP-FAILURE|Access-Reject)(?:\s+({MAC_RE}))?",
    re.IGNORECASE,
)
RADIUS_VLAN_LOG_RE = re.compile(
    r"(?:RADIUS:\s*VLAN ID\s+(\d+)|Tunnel-Private-Group-Id[^\n]*?['\"](\d+)['\"]|\bvlan_?id=(\d+))",
    re.IGNORECASE,
)
STA_MAC_LOG_RE = re.compile(rf"\bSTA\s+({MAC_RE})\b", re.IGNORECASE)
FDB_LOCKED_RE = re.compile(
    rf"^({MAC_RE})\s+.*\bdev\s+(swp[1-4])\b.*\blocked\b", re.IGNORECASE
)

stop_event = threading.Event()


def setup_logging() -> logging.Logger:
    logger = logging.getLogger("nac-controller")
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter(
        "[nac-controller] %(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    fmt.converter = time.gmtime

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    fh = logging.FileHandler(LOG_FILE)
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger


log = setup_logging()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_unicast_mac(mac: str) -> bool:
    mac = mac.lower()
    if mac == "00:00:00:00:00:00":
        return False
    first_octet = int(mac.split(":")[0], 16)
    return (first_octet & 1) == 0


def run_cmd(cmd: list[str], ignore_error: bool = False) -> Tuple[int, str, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 and not ignore_error:
        log.warning("Command failed (%d): %s | stderr=%s", proc.returncode, " ".join(cmd), proc.stderr.strip())
    return proc.returncode, proc.stdout, proc.stderr


# --- Pure Python RFC 2865 / RFC 2868 / RFC 2869 RADIUS Client ---

_req_id_lock = threading.Lock()
_req_id_counter = os.urandom(1)[0]


def next_radius_id() -> int:
    global _req_id_counter
    with _req_id_lock:
        _req_id_counter = (_req_id_counter + 1) % 256
        return _req_id_counter


def encode_radius_attr(attr_type: int, value: bytes) -> bytes:
    if len(value) > 253:
        raise ValueError(f"RADIUS attribute {attr_type} too long: {len(value)}")
    return struct.pack("!BB", attr_type, len(value) + 2) + value


def obfuscate_user_password(password: bytes, secret: bytes, req_auth: bytes) -> bytes:
    """RFC 2865 Section 5.2 User-Password MD5 XOR obfuscation."""
    if not password:
        padded = b"\x00" * 16
    else:
        rem = len(password) % 16
        padded = password + (b"\x00" * (16 - rem) if rem else b"")
    out = bytearray()
    prev = req_auth
    for offset in range(0, len(padded), 16):
        chunk = padded[offset : offset + 16]
        digest = hashlib.md5(secret + prev).digest()
        xored = bytes(a ^ b for a, b in zip(chunk, digest))
        out.extend(xored)
        prev = xored
    return bytes(out)


def parse_radius_response(
    data: bytes, expected_id: int, req_auth: bytes, secret: bytes
) -> Tuple[int, Optional[int], str]:
    if len(data) < 20:
        raise ValueError(f"Short RADIUS response: {len(data)} bytes")
    code, resp_id, length = struct.unpack("!BBH", data[:4])
    if resp_id != expected_id:
        raise ValueError(f"Mismatched RADIUS id: got {resp_id}, expected {expected_id}")
    if length > len(data) or length < 20:
        raise ValueError(f"Invalid RADIUS length: {length} vs {len(data)}")

    resp_auth = data[4:20]
    attrs_bytes = data[20:length]
    expected_auth = hashlib.md5(data[:4] + req_auth + attrs_bytes + secret).digest()
    if resp_auth != expected_auth:
        raise ValueError("Invalid RADIUS Response Authenticator")

    vlan_id: Optional[int] = None
    reply_msgs: list[str] = []
    pos = 0
    while pos + 2 <= len(attrs_bytes):
        attr_type = attrs_bytes[pos]
        attr_len = attrs_bytes[pos + 1]
        if attr_len < 2 or pos + attr_len > len(attrs_bytes):
            break
        val = attrs_bytes[pos + 2 : pos + attr_len]
        pos += attr_len

        if attr_type == 81:  # Tunnel-Private-Group-Id (RFC 2868)
            raw = val[1:] if (len(val) >= 1 and val[0] <= 0x1F) else val
            txt = raw.decode("utf-8", errors="ignore").strip()
            if txt.isdigit():
                vlan_id = int(txt)
        elif attr_type == 18:  # Reply-Message
            reply_msgs.append(val.decode("utf-8", errors="replace").strip())

    return code, vlan_id, "; ".join(m for m in reply_msgs if m)


def send_mab_access_request(iface: str, mac: str) -> Tuple[int, Optional[int], str]:
    """Send RFC 2865 MAB Access-Request with Call-Check + Message-Authenticator."""
    mac_colon = mac.lower()
    mac_hex = mac_colon.replace(":", "")
    req_id = next_radius_id()
    req_auth = os.urandom(16)

    user_bytes = mac_hex.encode("ascii")
    enc_pw = obfuscate_user_password(user_bytes, RADIUS_SECRET, req_auth)

    attrs = b"".join(
        [
            encode_radius_attr(1, user_bytes),  # User-Name
            encode_radius_attr(2, enc_pw),  # User-Password
            encode_radius_attr(4, socket.inet_aton(NAS_IP)),  # NAS-IP-Address
            encode_radius_attr(5, struct.pack("!I", PORT_NUMBERS.get(iface, 0))),  # NAS-Port
            encode_radius_attr(6, struct.pack("!I", 10)),  # Service-Type = Call-Check (10)
            encode_radius_attr(31, mac_colon.encode("ascii")),  # Calling-Station-Id
            encode_radius_attr(32, f"nac-switch-{iface}".encode("ascii")),  # NAS-Identifier
            encode_radius_attr(80, b"\x00" * 16),  # Message-Authenticator placeholder
        ]
    )

    total_len = 20 + len(attrs)
    header = struct.pack("!BBH16s", RADIUS_ACCESS_REQUEST, req_id, total_len, req_auth)
    packet = header + attrs
    msg_auth = hmac.new(RADIUS_SECRET, packet, hashlib.md5).digest()
    packet = packet[:-16] + msg_auth

    last_err: Optional[Exception] = None
    for attempt in range(1, 4):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(3.0)
        try:
            sock.sendto(packet, (RADIUS_SERVER, RADIUS_PORT))
            resp, _ = sock.recvfrom(4096)
            return parse_radius_response(resp, req_id, req_auth, RADIUS_SECRET)
        except Exception as exc:
            last_err = exc
            log.warning(
                "RADIUS MAB attempt %d/3 for %s on %s failed: %s",
                attempt,
                mac_colon,
                iface,
                exc,
            )
        finally:
            sock.close()

    raise RuntimeError(f"RADIUS MAB request failed after 3 attempts: {last_err}")


def query_hostapd_sta_vlan(iface: str, mac: str) -> Optional[int]:
    """Query hostapd ctrl socket for STA <mac> to fetch vlan_id if omitted from event."""
    target = os.path.join(HOSTAPD_CTRL_DIR, iface)
    local = f"/tmp/nac-query-{iface}-{threading.get_ident()}.sock"
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    sock.settimeout(1.5)
    try:
        if os.path.exists(local):
            os.unlink(local)
        sock.bind(local)
        sock.connect(target)
        sock.send(f"STA {mac.lower()}".encode("ascii"))
        resp = sock.recv(4096).decode("utf-8", errors="ignore")
        m = re.search(r"(?:^|\n)vlan_id=(\d+)", resp)
        if m:
            return int(m.group(1))
    except Exception as exc:
        log.debug("STA query failed for %s on %s: %s", mac, iface, exc)
    finally:
        sock.close()
        if os.path.exists(local):
            try:
                os.unlink(local)
            except OSError:
                pass
    return None


class NACController:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.dot1x_attempted: Dict[str, bool] = {p: False for p in PORTS}
        self.last_logged_vlan: Dict[str, Optional[int]] = {p: None for p in PORTS}
        self.last_logged_mac: Dict[str, Optional[str]] = {p: None for p in PORTS}
        self.pending_mab_timers: Dict[str, threading.Timer] = {}
        self.mab_reject_cooldown: Dict[Tuple[str, str], float] = {}
        self.state: Dict[str, dict] = {
            p: {
                "mode": "LOCKED",
                "mac": None,
                "vlan": QUARANTINE_VLAN,
                "message": "Port locked on quarantine VLAN 999 (awaiting 802.1X or MAB)",
                "timestamp": utc_now_iso(),
            }
            for p in PORTS
        }

    def persist_state_locked(self) -> None:
        tmp_path = f"{STATE_FILE}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(self.state, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp_path, STATE_FILE)

    def _cancel_mab_timer_locked(self, iface: str) -> None:
        timer = self.pending_mab_timers.pop(iface, None)
        if timer is not None:
            timer.cancel()

    def _apply_bridge_unlock(self, iface: str, mac: str, vlan: int) -> None:
        for old_vid in (QUARANTINE_VLAN, 10, 20, 30):
            if old_vid != vlan:
                run_cmd(["bridge", "vlan", "del", "vid", str(old_vid), "dev", iface], ignore_error=True)
        run_cmd(["bridge", "vlan", "add", "vid", str(vlan), "dev", iface, "pvid", "untagged"])
        run_cmd(["bridge", "fdb", "del", mac, "dev", iface, "master", "vlan", str(QUARANTINE_VLAN)], ignore_error=True)
        run_cmd(["bridge", "fdb", "replace", mac, "dev", iface, "master", "static", "vlan", str(vlan)])

    def _apply_bridge_lock(self, iface: str, mac: Optional[str]) -> None:
        for vid in (10, 20, 30):
            run_cmd(["bridge", "vlan", "del", "vid", str(vid), "dev", iface], ignore_error=True)
            if mac:
                run_cmd(["bridge", "fdb", "del", mac, "dev", iface, "master", "vlan", str(vid)], ignore_error=True)
        run_cmd(["bridge", "vlan", "add", "vid", str(QUARANTINE_VLAN), "dev", iface, "pvid", "untagged"])
        run_cmd(["bridge", "link", "set", "dev", iface, "learning", "on", "locked", "on", "mab", "on"])

    def unlock_port(self, iface: str, mac: str, vlan: int, mode: str, message: str) -> None:
        mac = mac.lower()
        if vlan not in ALLOWED_VLANS:
            log.warning("Refusing to unlock %s for %s into disallowed VLAN %s", iface, mac, vlan)
            return

        with self.lock:
            self._cancel_mab_timer_locked(iface)
            cur = self.state[iface]
            if cur["mode"] == mode and cur["mac"] == mac and cur["vlan"] == vlan:
                return
            self._apply_bridge_unlock(iface, mac, vlan)
            self.state[iface] = {
                "mode": mode,
                "mac": mac,
                "vlan": vlan,
                "message": message,
                "timestamp": utc_now_iso(),
            }
            self.persist_state_locked()
            log.info(
                "UNLOCK %s -> mode=%s mac=%s vlan=%d (%s)",
                iface,
                mode,
                mac,
                vlan,
                message,
            )

    def lock_port(self, iface: str, mac: Optional[str], message: str, suppress_mab: bool = True) -> None:
        with self.lock:
            if suppress_mab:
                self.dot1x_attempted[iface] = True
            self._cancel_mab_timer_locked(iface)
            known_mac = (mac or self.state[iface].get("mac") or self.last_logged_mac.get(iface))
            if known_mac:
                known_mac = known_mac.lower()
            cur = self.state[iface]
            if cur["mode"] == "LOCKED" and cur["vlan"] == QUARANTINE_VLAN and cur["mac"] == known_mac and cur["message"] == message:
                return
            self._apply_bridge_lock(iface, known_mac)
            self.state[iface] = {
                "mode": "LOCKED",
                "mac": known_mac,
                "vlan": QUARANTINE_VLAN,
                "message": message,
                "timestamp": utc_now_iso(),
            }
            self.persist_state_locked()
            log.info(
                "LOCK %s -> mode=LOCKED mac=%s vlan=%d (%s)",
                iface,
                known_mac,
                QUARANTINE_VLAN,
                message,
            )

    def handle_hostapd_line(self, iface: str, line: str, source: str) -> None:
        clean = re.sub(r"^<\d+>", "", line.strip())
        if not clean:
            return

        m_sta = STA_MAC_LOG_RE.search(clean)
        if m_sta:
            with self.lock:
                self.last_logged_mac[iface] = m_sta.group(1).lower()

        m_vlan_log = RADIUS_VLAN_LOG_RE.search(clean)
        if m_vlan_log:
            vid_str = next((g for g in m_vlan_log.groups() if g), None)
            if vid_str and int(vid_str) in ALLOWED_VLANS:
                with self.lock:
                    self.last_logged_vlan[iface] = int(vid_str)

        m_conn = CONNECTED_RE.search(clean)
        if m_conn:
            mac = m_conn.group(1).lower()
            vlan_id = int(m_conn.group(2)) if m_conn.group(2) else None
            if vlan_id is None:
                vlan_id = query_hostapd_sta_vlan(iface, mac)
            if vlan_id is None:
                with self.lock:
                    vlan_id = self.last_logged_vlan.get(iface)
            with self.lock:
                self.dot1x_attempted[iface] = True
            if vlan_id in ALLOWED_VLANS:
                self.unlock_port(
                    iface,
                    mac,
                    vlan_id,
                    mode="802.1X",
                    message=f"802.1X PEAP Access-Accept via hostapd ({source}) -> VLAN {vlan_id}",
                )
            else:
                log.warning(
                    "AP-STA-CONNECTED on %s for %s without valid VLAN (got %s); keeping locked",
                    iface,
                    mac,
                    vlan_id,
                )
            return

        m_start = EAP_STARTED_RE.search(clean)
        if m_start:
            mac = m_start.group(1).lower() if m_start.group(1) else None
            with self.lock:
                self.dot1x_attempted[iface] = True
                self.last_logged_vlan[iface] = None
                self._cancel_mab_timer_locked(iface)
                if mac:
                    self.last_logged_mac[iface] = mac
            log.info("802.1X EAP started on %s (mac=%s, source=%s) — MAB suppressed", iface, mac, source)
            return

        m_disc = DISCONNECTED_RE.search(clean)
        if m_disc:
            mac = m_disc.group(1).lower()
            self.lock_port(
                iface,
                mac,
                message=f"802.1X station disconnected ({source}) — port locked on VLAN 999",
                suppress_mab=True,
            )
            return

        m_fail = EAP_FAILURE_RE.search(clean)
        if m_fail:
            mac = m_fail.group(1).lower() if m_fail.group(1) else None
            self.lock_port(
                iface,
                mac,
                message=f"802.1X EAP failure / Access-Reject ({source}) — port locked on VLAN 999 (MAB suppressed)",
                suppress_mab=True,
            )
            return

    def handle_locked_fdb(self, iface: str, mac: str) -> None:
        mac = mac.lower()
        if not is_unicast_mac(mac):
            return

        with self.lock:
            cur = self.state[iface]
            if cur["mode"] != "LOCKED":
                return
            if self.dot1x_attempted[iface]:
                log.debug("Ignoring locked FDB for %s on %s (802.1X attempted; MAB suppressed)", mac, iface)
                return
            if iface in self.pending_mab_timers:
                return
            last_reject = self.mab_reject_cooldown.get((iface, mac), 0.0)
            if time.monotonic() - last_reject < 15.0:
                return

            log.info(
                "Locked FDB detected on %s for %s; scheduling MAB check in %.1fs",
                iface,
                mac,
                MAB_GRACE_SECONDS,
            )
            timer = threading.Timer(MAB_GRACE_SECONDS, self._run_mab_check, args=(iface, mac))
            timer.daemon = True
            self.pending_mab_timers[iface] = timer
            timer.start()

    def _run_mab_check(self, iface: str, mac: str) -> None:
        with self.lock:
            self.pending_mab_timers.pop(iface, None)
            if self.state[iface]["mode"] != "LOCKED":
                return
            if self.dot1x_attempted[iface]:
                log.info("Skipping MAB on %s for %s: 802.1X was attempted", iface, mac)
                return

        log.info("Sending RADIUS MAB Access-Request for %s on %s -> %s:%d", mac, iface, RADIUS_SERVER, RADIUS_PORT)
        try:
            code, vlan_id, reply_msg = send_mab_access_request(iface, mac)
        except Exception as exc:
            log.error("MAB RADIUS error for %s on %s: %s", mac, iface, exc)
            return

        with self.lock:
            if self.state[iface]["mode"] != "LOCKED" or self.dot1x_attempted[iface]:
                log.info("Discarding stale MAB response for %s on %s (port state changed)", mac, iface)
                return

        if code == RADIUS_ACCESS_ACCEPT and vlan_id in ALLOWED_VLANS:
            msg = reply_msg or f"RADIUS MAB Access-Accept -> VLAN {vlan_id}"
            self.unlock_port(iface, mac, vlan_id, mode="MAB", message=msg)
        else:
            with self.lock:
                self.mab_reject_cooldown[(iface, mac)] = time.monotonic()
            msg = f"RADIUS MAB rejected/no valid VLAN (code={code}, vlan={vlan_id}, reply='{reply_msg}')"
            log.warning("MAB DENIED for %s on %s: %s", mac, iface, msg)
            self.lock_port(iface, mac, message=msg, suppress_mab=False)

    def scan_existing_fdb(self) -> None:
        rc, out, _ = run_cmd(["bridge", "fdb", "show", "br", "br0"], ignore_error=True)
        if rc != 0:
            return
        for line in out.splitlines():
            m = FDB_LOCKED_RE.search(line.strip())
            if m:
                self.handle_locked_fdb(m.group(2), m.group(1))


def hostapd_ctrl_worker(controller: NACController, iface: str, ready_evt: threading.Event) -> None:
    target = os.path.join(HOSTAPD_CTRL_DIR, iface)
    local = f"/tmp/nac-ctrl-{iface}.sock"
    first_ready = False

    while not stop_event.is_set():
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            if os.path.exists(local):
                os.unlink(local)
            sock.bind(local)
            os.chmod(local, 0o666)
            sock.connect(target)
            sock.settimeout(2.0)
            sock.send(b"ATTACH")
            resp = sock.recv(1024).decode("utf-8", errors="ignore").strip()
            if resp != "OK":
                log.warning("hostapd ATTACH on %s returned %r", iface, resp)
            else:
                log.info("Attached to hostapd control socket %s", target)
            if not first_ready:
                first_ready = True
                ready_evt.set()

            while not stop_event.is_set():
                rlist, _, _ = select.select([sock], [], [], 1.0)
                if not rlist:
                    continue
                data = sock.recv(4096).decode("utf-8", errors="ignore")
                for line in data.splitlines():
                    controller.handle_hostapd_line(iface, line, source="ctrl")
        except Exception as exc:
            log.warning("hostapd ctrl loop error on %s: %s (retrying in 1s)", iface, exc)
            if not first_ready:
                first_ready = True
                ready_evt.set()
            time.sleep(1.0)
        finally:
            try:
                sock.send(b"DETACH")
            except Exception:
                pass
            sock.close()
            if os.path.exists(local):
                try:
                    os.unlink(local)
                except OSError:
                    pass


def hostapd_log_tailer(controller: NACController, iface: str) -> None:
    log_path = f"/var/log/hostapd-{iface}.log"
    while not stop_event.is_set() and not os.path.exists(log_path):
        time.sleep(0.2)

    if stop_event.is_set():
        return

    with open(log_path, "r", encoding="utf-8", errors="replace") as fh:
        while not stop_event.is_set():
            line = fh.readline()
            if not line:
                time.sleep(0.2)
                continue
            controller.handle_hostapd_line(iface, line, source="log")


def bridge_fdb_monitor(controller: NACController, ready_evt: threading.Event) -> None:
    while not stop_event.is_set():
        proc = subprocess.Popen(
            ["bridge", "monitor", "fdb"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        log.info("Started 'bridge monitor fdb' (pid=%d)", proc.pid)
        ready_evt.set()
        controller.scan_existing_fdb()

        try:
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                if stop_event.is_set():
                    break
                line = raw_line.strip()
                if not line or line.startswith("Deleted"):
                    continue
                m = FDB_LOCKED_RE.search(line)
                if m:
                    mac, iface = m.group(1), m.group(2)
                    controller.handle_locked_fdb(iface, mac)
        except Exception as exc:
            log.warning("bridge monitor fdb error: %s", exc)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
        if not stop_event.is_set():
            time.sleep(1.0)


def main() -> int:
    def handle_signal(signum: int, _frame: object) -> None:
        log.info("Received signal %d; shutting down nac-controller", signum)
        stop_event.set()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    log.info(
        "Starting NAC controller (RADIUS=%s:%d, MAB_GRACE_SECONDS=%.1f)",
        RADIUS_SERVER,
        RADIUS_PORT,
        MAB_GRACE_SECONDS,
    )
    controller = NACController()

    ready_events: list[threading.Event] = []
    threads: list[threading.Thread] = []

    for iface in PORTS:
        ctrl_ready = threading.Event()
        ready_events.append(ctrl_ready)
        t_ctrl = threading.Thread(
            target=hostapd_ctrl_worker,
            args=(controller, iface, ctrl_ready),
            name=f"hostapd-ctrl-{iface}",
            daemon=True,
        )
        t_ctrl.start()
        threads.append(t_ctrl)

        t_log = threading.Thread(
            target=hostapd_log_tailer,
            args=(controller, iface),
            name=f"hostapd-log-{iface}",
            daemon=True,
        )
        t_log.start()
        threads.append(t_log)

    fdb_ready = threading.Event()
    ready_events.append(fdb_ready)
    t_fdb = threading.Thread(
        target=bridge_fdb_monitor,
        args=(controller, fdb_ready),
        name="bridge-fdb-monitor",
        daemon=True,
    )
    t_fdb.start()
    threads.append(t_fdb)

    for evt in ready_events:
        evt.wait(timeout=5.0)

    with controller.lock:
        controller.persist_state_locked()
    log.info("NAC controller ready; state persisted to %s", STATE_FILE)

    while not stop_event.is_set():
        stop_event.wait(timeout=1.0)

    return 0


if __name__ == "__main__":
    sys.exit(main())
