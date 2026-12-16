#!/usr/bin/env python3
"""
Generate static lab web content on c2srv for:
  - portal.corp-lab.example (198.51.100.20:80) — varied sizes for normal browsing
  - updates.corp-lab.example (198.51.100.30:80) — APT-like InRelease + healthz
"""

import json
from pathlib import Path


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main() -> None:
    portal = Path("/var/www/portal")
    updates = Path("/var/www/updates")

    # 1. /index.html (~1.4 KB)
    write_text(
        portal / "index.html",
        """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Corp-Lab Intranet Portal</title></head>
<body>
  <h1>Corp-Lab Intranet Portal</h1>
  <p>Internal branch portal hosted on RFC 5737 lab address 198.51.100.20.</p>
  <ul>
    <li><a href="/docs/onboarding.html">Employee Onboarding Guide</a></li>
    <li><a href="/news/weekly.html">Weekly Engineering Digest</a></li>
    <li><a href="/assets/handbook.txt">Operations Handbook (Plain Text)</a></li>
    <li><a href="/api/catalog.json">Service Catalog JSON</a></li>
  </ul>
  <p>All hosts and endpoints in this environment are lab-only and isolated.</p>
</body>
</html>
""",
    )

    # 2. /docs/onboarding.html (~6.5 KB)
    onboarding_sections = []
    for i in range(1, 21):
        onboarding_sections.append(
            f"<h2>Section {i}: Branch Workstation Setup</h2>\n"
            f"<p>Step {i} covers standard branch network onboarding procedures, "
            f"local intranet bookmarks, security awareness policies, and helpdesk "
            f"escalation paths for branch workstations in the 10.20.0.0/24 subnet. "
            f"Verify DNS resolution against the internal lab resolver before opening tickets.</p>\n"
        )
    write_text(
        portal / "docs" / "onboarding.html",
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Onboarding Guide</title></head><body><h1>Onboarding Guide</h1>\n"
        + "".join(onboarding_sections)
        + "</body></html>\n",
    )

    # 3. /news/weekly.html (~14 KB)
    articles = []
    for week in range(1, 36):
        articles.append(
            f"<article><h2>Branch Operations Bulletin #{week}</h2>"
            f"<p>Routine maintenance window scheduled for core OSPF and BGP lab routers. "
            f"Telemetry mirrors on the branch Open vSwitch remain active for passive Zeek inspection. "
            f"Package mirrors on updates.corp-lab.example are refreshed on a regular schedule. "
            f"No user action is required during scheduled router policy audits.</p></article>\n"
        )
    write_text(
        portal / "news" / "weekly.html",
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Weekly Engineering Digest</title></head><body><h1>Weekly Digest</h1>\n"
        + "".join(articles)
        + "</body></html>\n",
    )

    # 4. /assets/handbook.txt (~38 KB)
    handbook_lines = [
        "CORP-LAB BRANCH OPERATIONS HANDBOOK (ISOLATED LAB EDITION)\n",
        "=" * 64 + "\n\n",
    ]
    for chap in range(1, 140):
        handbook_lines.append(
            f"[{chap:03d}] Standard Operating Procedure: Verify link status, routing adjacencies, "
            f"firewall counters, and passive network sensor logs before applying production changes. "
            f"Document every rollback procedure and confirm end-to-end reachability after approval.\n"
        )
    write_text(portal / "assets" / "handbook.txt", "".join(handbook_lines))

    # 5. /api/catalog.json (~3.6 KB)
    catalog = {
        "environment": "corp-lab",
        "services": [
            {
                "id": f"svc-{idx:02d}",
                "name": f"branch-service-{idx:02d}",
                "owner": "platform-ops",
                "status": "healthy",
                "endpoint": f"http://portal.corp-lab.example/service/{idx:02d}",
            }
            for idx in range(1, 26)
        ],
    }
    write_text(portal / "api" / "catalog.json", json.dumps(catalog, indent=2) + "\n")

    # 6. /dists/noble/InRelease (~1.1 KB realistic APT repo metadata)
    inrelease = """-----BEGIN PGP SIGNED MESSAGE-----
Hash: SHA512

Origin: CorpLab-Mirror
Label: CorpLab-Ubuntu-Noble
Suite: noble
Version: 24.04
Codename: noble
Date: Tue, 15 Dec 2026 00:00:00 UTC
Acquire-By-Hash: yes
Architectures: amd64
Components: main restricted universe
Description: Internal lab-only Ubuntu 24.04 package mirror metadata (benign control)
SHA256:
 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef  142810 main/binary-amd64/Packages
 1123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef   38412 main/binary-amd64/Packages.gz
 2123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef   29104 universe/binary-amd64/Packages.xz
 3123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef    1840 main/binary-amd64/Release
-----BEGIN PGP SIGNATURE-----

iQIzBAEBCgAdFiEE000000000000000000000000000000000000000000000000
LABONLYPLACEHOLDERSIGNATUREFORBENIGNPERIODICCONTROLFLOWTEST00001
=LAB0
-----END PGP SIGNATURE-----
"""
    write_text(updates / "dists" / "noble" / "InRelease", inrelease)
    write_text(updates / "healthz", "ok\n")

    print("Generated static lab content under /var/www/portal and /var/www/updates")


if __name__ == "__main__":
    main()
