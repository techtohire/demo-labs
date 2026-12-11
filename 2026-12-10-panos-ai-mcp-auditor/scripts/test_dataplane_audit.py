#!/usr/bin/env python3
"""Live 3-zone dataplane security verification before and after AI + MCP firewall remediation."""
import subprocess


def docker_id(label: str) -> str:
    out = subprocess.check_output(["docker", "ps", "--format", "{{.ID}} {{.Names}}"], text=True)
    for line in out.splitlines():
        cid, name = line.split(" ", 1)
        if label in name:
            return cid
    raise RuntimeError(f"GNS3 Docker container matching '{label}' not found")


def probe(cid: str, cmd: str) -> tuple[int, str]:
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip().replace("\n", " ")
    return p.returncode, out[:90]


def main() -> None:
    ext = docker_id("ext-client-01")
    corp = docker_id("corp-desktop-01")

    tests = [
        (ext,  "ext-client-01   -> dmz-web-01 HTTP:80    (untrust->dmz)",     "curl -sS -m 3 -o /dev/null -w 'HTTP %{http_code}' http://198.51.100.20/"),
        (ext,  "ext-client-01   -> dmz-web-01 HTTPS:443  (untrust->dmz)",     "curl -skS -m 3 -o /dev/null -w 'HTTPS %{http_code}' https://198.51.100.20/"),
        (ext,  "ext-client-01   -> dmz-web-01 Admin:8080 (ANY/ANY CHECK!)",   "curl -sS -m 3 -o /dev/null -w 'HTTP %{http_code}' http://198.51.100.20:8080/"),
        (corp, "corp-desktop-01 -> dmz-web-01 HTTPS:443  (trust->dmz)",       "curl -skS -m 3 -o /dev/null -w 'HTTPS %{http_code}' https://198.51.100.20/"),
        (corp, "corp-desktop-01 -> ext-client-01 HTTP:80 (trust->untrust)",   "curl -sS -m 3 -o /dev/null -w 'HTTP %{http_code}' http://203.0.113.10/"),
        (corp, "corp-desktop-01 -> ext-client-01 Telnet:23 (CLEARTEXT CHECK)","nc -z -w 3 203.0.113.10 23 && echo 'OPEN (EXPOSED!)' || echo 'BLOCKED (SECURED)'"),
    ]
    print("Live 3-zone dataplane probes through fw-edge-01:")
    for cid, label, cmd in tests:
        rc, res = probe(cid, cmd)
        print(f"  {label:56s} => rc={rc:<2d} {res}")


if __name__ == "__main__":
    main()
