#!/usr/bin/env python3
"""configs/compile_and_deploy.py — Compiles Google Capirca policies to Cisco IOS + Linux iptables and deploys via pinned SSHv2."""
import base64
import json
import sys
from pathlib import Path
import paramiko
from capirca.lib import cisco, iptables, naming, policy

DEF_DIR = "/etc/capirca/def"
FW_HOST = "10.80.10.1"


def compile_policy(pol_path: str, out_dir: str) -> dict:
    defs = naming.Naming(DEF_DIR)
    pol_text = Path(pol_path).read_text()
    pol = policy.ParsePolicy(pol_text, defs, optimize=True)

    cisco_acl = str(cisco.Cisco(pol, exp_info=2))
    ipt_rules = str(iptables.Iptables(pol, exp_info=2))

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(pol_path).stem
    acl_file = out / f"{stem}.acl"
    ipt_file = out / f"{stem}.ipt"
    acl_file.write_text(cisco_acl)
    ipt_file.write_text(ipt_rules)

    # Translate Capirca's native iptables-restore chains & rules into an atomic iptables-nft script
    # while preserving Edge-FRR-FW INPUT rules (management SSH guard) cleanly.
    exec_lines = [
        "#!/bin/sh",
        "set -e",
        "iptables-nft -F FORWARD",
        "iptables-nft -P FORWARD DROP",
        "for ch in $(iptables-nft -S | awk '/^-N F_/ {print $2}'); do iptables-nft -F \"$ch\" 2>/dev/null || true; iptables-nft -X \"$ch\" 2>/dev/null || true; done",
    ]
    rule_count = 0
    for ln in ipt_rules.splitlines():
        s = ln.strip()
        if not s or s.startswith("#") or s.startswith("*") or s == "COMMIT":
            continue
        if s.startswith(":F_"):
            ch = s.split()[0][1:]
            exec_lines.append(f"iptables-nft -N {ch}")
        elif s.startswith("-N F_"):
            exec_lines.append(f"iptables-nft {s}")
        elif s.startswith("-A FORWARD ") or s.startswith("-A F_"):
            s = s.replace("-m state --state ", "-m conntrack --ctstate ")
            exec_lines.append(f"iptables-nft {s}")
            rule_count += 1
    script_file = out / f"{stem}_apply.sh"
    script_file.write_text("\n".join(exec_lines) + "\n")
    return {
        "policy": stem,
        "cisco_acl_file": str(acl_file),
        "cisco_acl_lines": len(cisco_acl.splitlines()),
        "iptables_file": str(ipt_file),
        "iptables_rule_lines": rule_count,
        "apply_script": str(script_file),
    }


def deploy_to_fw(apply_script: str) -> str:
    cli = paramiko.SSHClient()
    cli.load_host_keys("/root/.ssh/known_hosts")
    cli.set_missing_host_key_policy(paramiko.RejectPolicy())
    cli.connect(
        hostname=FW_HOST,
        username="root",
        key_filename="/root/.ssh/id_ed25519",
        allow_agent=False,
        look_for_keys=False,
        timeout=10,
    )
    try:
        b64 = base64.b64encode(Path(apply_script).read_bytes()).decode()
        remote_cmd = (
            f"echo '{b64}' | base64 -d > /etc/capirca_apply.sh && "
            "chmod +x /etc/capirca_apply.sh && /etc/capirca_apply.sh && "
            "iptables-nft -L FORWARD -n --line-numbers"
        )
        _, stdout, stderr = cli.exec_command(remote_cmd)
        out = stdout.read().decode()
        rc = stdout.channel.recv_exit_status()
        if rc != 0:
            raise RuntimeError(f"Remote firewall apply failed ({rc}): {stderr.read().decode()}")
        return out
    finally:
        cli.close()


def main():
    if len(sys.argv) < 3:
        print("Usage: compile_and_deploy.py <pol_file> <out_dir> [--deploy]", file=sys.stderr)
        sys.exit(2)
    res = compile_policy(sys.argv[1], sys.argv[2])
    if "--deploy" in sys.argv[3:]:
        fw_out = deploy_to_fw(res["apply_script"])
        res["deployed"] = True
        res["fw_rules_active"] = len(fw_out.splitlines())
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
