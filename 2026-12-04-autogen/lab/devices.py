"""Synthetic IOS-style switch model for the CAB lab. No real devices. Parses a small
subset of IOS config (vlan, name, ip access-list extended, permit/deny, interface,
ip access-group) and can render show output + run a policy compliance check.
Addressing uses RFC5737/TEST-NET doc ranges only."""
import re

def base_device(name, mgmt_ip):
    return {
        "name": name, "mgmt_ip": mgmt_ip,
        "vlans": {10: "DATA", 20: "VOICE", 99: "MGMT"},
        "acls": {},                      # name -> list of ace strings
        "intf_acl_in": {},               # interface -> acl name
        "svi": {},                       # vlan -> ip
    }

def apply_config(dev, cfg):
    """Apply a config block to the device model; returns list of applied/err lines."""
    log = []
    cur_acl = None; cur_intf = None
    for raw in cfg.splitlines():
        line = raw.strip()
        if not line or line.startswith("!"):
            continue
        low = line.lower()
        m = re.match(r"vlan (\d+)$", low)
        if m:
            vid = int(m.group(1)); cur_acl = None; cur_intf = None
            if vid in dev["vlans"]:
                log.append(f"% VLAN {vid} already exists ({dev['vlans'][vid]})")
            else:
                dev["vlans"][vid] = f"VLAN{vid}"
                log.append(f"vlan {vid} created")
            dev["_last_vlan"] = vid
            continue
        m = re.match(r"name (\S+)$", line, re.I)
        if m and dev.get("_last_vlan") and cur_acl is None and cur_intf is None:
            dev["vlans"][dev["_last_vlan"]] = m.group(1); log.append(f"vlan {dev['_last_vlan']} name {m.group(1)}"); continue
        m = re.match(r"ip access-list extended (\S+)$", line, re.I)
        if m:
            cur_acl = m.group(1); dev["acls"].setdefault(cur_acl, []); cur_intf = None
            log.append(f"acl {cur_acl} open"); continue
        if cur_acl and re.match(r"(permit|deny) ", low):
            dev["acls"][cur_acl].append(line); log.append(f"  {cur_acl}: {line}"); continue
        m = re.match(r"interface (\S+)$", line, re.I)
        if m:
            cur_intf = m.group(1); cur_acl = None; log.append(f"interface {cur_intf}"); continue
        m = re.match(r"ip address (\S+) (\S+)$", line, re.I)
        if m and cur_intf:
            dev["svi"][cur_intf] = m.group(1); log.append(f"  {cur_intf} ip {m.group(1)}"); continue
        m = re.match(r"ip access-group (\S+) (in|out)$", line, re.I)
        if m and cur_intf:
            if m.group(2).lower() == "in":
                dev["intf_acl_in"][cur_intf] = m.group(1)
            log.append(f"  {cur_intf} access-group {m.group(1)} {m.group(2)}"); continue
        log.append(f"  (ignored) {line}")
    dev.pop("_last_vlan", None)
    return log

def show_vlan_brief(dev):
    rows = ["VLAN Name                             Status    Ports"]
    for vid in sorted(dev["vlans"]):
        rows.append(f"{vid:<4} {dev['vlans'][vid]:<32} active")
    return "\n".join(rows)

def show_acls(dev):
    if not dev["acls"]: return "(no extended ACLs)"
    out = []
    for name, aces in dev["acls"].items():
        out.append(f"Extended IP access list {name}")
        for i, ace in enumerate(aces, 1):
            out.append(f" {i*10} {ace}")
    for intf, acl in dev["intf_acl_in"].items():
        out.append(f"  (applied: {intf} -> {acl} inbound)")
    return "\n".join(out)

def compliance(dev, mgmt_net="198.51.100.0", data_net="192.0.2.0"):
    """Check the applied state against the CAB policy. Returns (ok, [checks]).
    Accepts any newly-added guest VLAN in the approved range 50-79 (no collision with the
    base 10/20/99)."""
    checks = []
    def add(ok, msg): checks.append((ok, msg))
    base = {10, 20, 99}
    new_vlans = [v for v in dev["vlans"] if v not in base]
    in_range = bool(new_vlans) and all(50 <= v <= 79 for v in new_vlans)
    add(in_range, f"new guest VLAN {sorted(new_vlans)} in approved range 50-79 (no collision)")
    guest_acls = [n for n, aces in dev["acls"].items()
                  if any("permit" in a.lower() or "deny" in a.lower() for a in aces)]
    # find the acl applied inbound on the guest SVI (Vlan60) or any intf
    applied = {acl for acl in dev["intf_acl_in"].values()}
    add(bool(applied), "an ACL is applied inbound on an interface")
    # gather all aces across applied acls
    aces = []
    for acl in applied:
        aces += [a.lower() for a in dev["acls"].get(acl, [])]
    def denies(net):
        return any(a.startswith("deny") and net in a for a in aces)
    def denies_logged(net):
        return any(a.startswith("deny") and net in a and "log" in a for a in aces)
    add(denies(mgmt_net), f"denies guest -> management {mgmt_net}/24")
    add(denies_logged(mgmt_net), f"deny to management is logged")
    add(denies(data_net), f"denies guest -> data {data_net}/24")
    broad = any(re.search(r"permit ip any any", a) for a in aces)
    add(not broad, "no overly-broad 'permit ip any any'")
    ok = all(c[0] for c in checks)
    return ok, checks
