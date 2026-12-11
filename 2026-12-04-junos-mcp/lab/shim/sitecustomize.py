# DISCLOSED LAB SHIM (not part of junos-mcp-server).
# Replaces PyEZ's Device/Config transport so the UNMODIFIED Juniper
# junos-mcp-server can talk to two *simulated* Junos MX routers on loopback
# instead of real hardware. All MCP protocol traffic, tool dispatch and the
# gpt-4.1 agent's reasoning are real; only the device I/O is simulated, and
# the Junos output is realistic lab config (not captured from a live device).
import copy
from lxml import etree
import labconfigs

def _lines(txt):
    return [l for l in txt.strip().splitlines() if l.strip()]

class _Rpc:
    def __init__(self, dev): self._dev = dev
    def get_commit_information(self):
        pending = "rollback pending" if self._dev._pending else ""
        xml = (
            "<commit-information><commit-history>"
            f"<sequence-number>0</sequence-number><user>netops</user>"
            f"<commit-confirmed>{pending}</commit-confirmed>"
            "</commit-history></commit-information>"
        )
        return etree.fromstring(xml)

class FakeDevice:
    def __init__(self, *a, **kw):
        self.hostname = kw.get("host")
        name, cfg = labconfigs.BY_HOST[self.hostname]
        self._name = name
        self._running = _lines(cfg)
        self._pending = False
        self._last_compare = ""
        self.connected = False
        self.timeout = kw.get("timeout", 360)
        self.rpc = _Rpc(self)
        self._facts = {
            "hostname": name, "model": "MX240", "serialnumber": "LAB" + name[-1].upper(),
            "version": "23.4R2-S3.9", "fqdn": name + ".lab.example", "personality": "MX",
            "domain": "lab.example", "RE0": {"status": "OK", "model": "RE-S-1800x4"},
        }
    # context-manager / lifecycle
    def open(self, *a, **k): self.connected = True; return self
    def close(self, *a, **k): self.connected = False; return self
    def __enter__(self): self.open(); return self
    def __exit__(self, *a): self.close()
    # facts
    @property
    def facts(self): return self._facts
    def facts_refresh(self, *a, **k): return self._facts
    # operational CLI
    def cli(self, command, warning=False, **k):
        c = command.strip()
        if "show configuration" in c and "display set" in c:
            return "\n".join(self._running) + "\n"
        if "compare rollback" in c:
            return self._last_compare or "\n"
        if c.startswith("show system commit"):
            pend = "  (commit confirmed, rollback pending)" if self._pending else ""
            return f"0   2026-12-04 21:40:11 PST by netops via netconf{pend}\n"
        if "show bgp summary" in c:
            peer = "198.51.100.2" if self._name == "mx-core-a" else "198.51.100.6"
            asn = "64512" if self._name == "mx-core-a" else "64520"
            return (f"Groups: 1 Peers: 1 Down peers: 0\n"
                    f"Peer               AS      InPkt   OutPkt    State|#Active/Received/Accepted/Damped\n"
                    f"{peer}   {asn}        184      181   2/3/3/0              0/0/0/0\n")
        return f"{self._name}: command accepted\n"

class FakeConfig:
    def __init__(self, dev, mode=None, **k):
        self.dev = dev; self.cand = None
    def lock(self): return True
    def unlock(self): return True
    def rollback(self, *a, **k): self.cand = None; return True
    def load(self, text, format="set", **k):
        cand = copy.deepcopy(self.dev._running)
        for raw in text.strip().splitlines():
            line = raw.strip()
            if not line: continue
            if line.startswith("delete "):
                tgt = line[len("delete "):].strip()
                cand = [l for l in cand if not (l == "set " + tgt or l.startswith("set " + tgt + " ") or l.startswith("set " + tgt))]
            elif line.startswith("set "):
                if line not in cand: cand.append(line)
        self.cand = cand
        return True
    def diff(self, **k):
        if self.cand is None: return None
        run = self.dev._running
        added = [l for l in self.cand if l not in run]
        removed = [l for l in run if l not in self.cand]
        if not added and not removed: return None
        out = ["[edit]  (show | compare | display set)"]
        out += ["- " + l for l in removed]
        out += ["+ " + l for l in added]
        return "\n".join(out) + "\n"
    def commit_check(self, **k): return True
    def commit(self, comment=None, confirm=None, timeout=None, **k):
        d = self.diff()
        if self.cand is not None:
            self.dev._running = self.cand
            if d: self.dev._last_compare = d
        self.cand = None
        self.dev._pending = bool(confirm)
        return True

# ---- install the shim into PyEZ before jmcp binds the names ----
import jnpr.junos
import jnpr.junos.utils.config as _cfgmod
jnpr.junos.Device = FakeDevice
_cfgmod.Config = FakeConfig
