#!/usr/bin/env python3
"""Renders clean light-background orthogonal SVG + PNG topology diagram for LLDAP Demo #180."""
import pathlib
import subprocess

OUT_DIR = pathlib.Path(__file__).resolve().parent.parent / "gns3"
SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
  <defs>
    <marker id="arrBlue" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
      <polygon points="0 0, 10 3.5, 0 7" fill="#2563EB"/>
    </marker>
    <marker id="arrGreen" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
      <polygon points="0 0, 10 3.5, 0 7" fill="#059669"/>
    </marker>
    <marker id="arrRed" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
      <polygon points="0 0, 10 3.5, 0 7" fill="#DC2626"/>
    </marker>
  </defs>

  <rect width="1280" height="720" fill="#F8FAFC"/>
  <rect x="24" y="20" width="1232" height="68" rx="12" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.5"/>
  <text x="48" y="50" font-family="DejaVu Sans, Arial, sans-serif" font-size="22" font-weight="700" fill="#0F172A">LLDAP v0.6.4 — Segmented Zero-Trust LDAPv3 &amp; NetOps RBAC Lab</text>
  <text x="48" y="74" font-family="DejaVu Sans, Arial, sans-serif" font-size="13.5" fill="#475569">4-Node GNS3 Topology • RFC 4511 LDAPv3 Bind/Group Search (:3890) • GraphQL Instant Revocation (:17170) • iptables-nft Hairpin Isolation</text>

  <!-- Zone Boxes -->
  <rect x="34" y="116" width="276" height="456" rx="12" fill="#EFF6FF" stroke="#93C5FD" stroke-width="1.8" stroke-dasharray="6,4"/>
  <text x="48" y="142" font-family="DejaVu Sans, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#1D4ED8">WORKSTATION ZONE (10.187.10.0/24)</text>

  <rect x="344" y="116" width="548" height="456" rx="12" fill="#F0FDF4" stroke="#86EFAC" stroke-width="1.8" stroke-dasharray="6,4"/>
  <text x="362" y="142" font-family="DejaVu Sans, Arial, sans-serif" font-size="13" font-weight="700" fill="#15803D">FIREWALL &amp; NETOPS GATEWAY ZONE (10.187.20.0/24)</text>

  <rect x="926" y="116" width="320" height="456" rx="12" fill="#FEF2F2" stroke="#FCA5A5" stroke-width="1.8" stroke-dasharray="6,4"/>
  <text x="944" y="142" font-family="DejaVu Sans, Arial, sans-serif" font-size="13" font-weight="700" fill="#B91C1C">IDENTITY ZONE (10.187.30.0/24)</text>

  <!-- Nodes -->
  <!-- NetOps-Client -->
  <rect x="64" y="346" width="216" height="122" rx="10" fill="#FFFFFF" stroke="#2563EB" stroke-width="2.2"/>
  <text x="172" y="376" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="15.5" font-weight="700" fill="#0F172A">NetOps-Client</text>
  <text x="172" y="398" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="12.5" fill="#2563EB">eth0: 10.187.10.10/24</text>
  <text x="172" y="420" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11.5" fill="#475569">netops-admin (admins)</text>
  <text x="172" y="438" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11.5" fill="#475569">readonly-auditor (ro)</text>
  <text x="172" y="456" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11" fill="#64748B">Template: FRR - LabForge</text>

  <!-- Core-NetOps-Gateway -->
  <rect x="498" y="168" width="248" height="122" rx="10" fill="#FFFFFF" stroke="#059669" stroke-width="2.2"/>
  <text x="622" y="198" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="15.5" font-weight="700" fill="#0F172A">Core-NetOps-Gateway</text>
  <text x="622" y="220" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="12.5" fill="#059669">eth0: 10.187.20.10/24</text>
  <text x="622" y="242" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11.5" fill="#475569">API :8080 (/bgp/status, /reset)</text>
  <text x="622" y="260" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11.5" fill="#475569">Live RFC 4511 LDAPv3 Client</text>
  <text x="622" y="278" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11" fill="#64748B">No stale group cache</text>

  <!-- Edge-Firewall-FRR -->
  <rect x="498" y="346" width="248" height="128" rx="10" fill="#FFFFFF" stroke="#D97706" stroke-width="2.4"/>
  <text x="622" y="376" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="15.5" font-weight="700" fill="#0F172A">Edge-Firewall-FRR</text>
  <text x="622" y="398" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="12" fill="#B45309">eth0: 10.187.10.1 | eth1: 10.187.20.1</text>
  <text x="622" y="416" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="12" fill="#B45309">eth2: 10.187.30.1</text>
  <text x="622" y="438" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11.5" fill="#475569">iptables-nft FORWARD DROP</text>
  <text x="622" y="458" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11" fill="#DC2626" font-weight="700">Blocks Client -&gt; LLDAP Direct</text>

  <!-- LLDAP-Server -->
  <rect x="962" y="346" width="248" height="128" rx="10" fill="#FFFFFF" stroke="#DC2626" stroke-width="2.2"/>
  <text x="1086" y="376" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="15.5" font-weight="700" fill="#0F172A">LLDAP-Server (v0.6.4)</text>
  <text x="1086" y="398" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="12.5" fill="#DC2626">eth0: 10.187.30.10/24</text>
  <text x="1086" y="420" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11.5" fill="#475569">LDAPv3 :3890 (dc=netops,dc=lab)</text>
  <text x="1086" y="438" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11.5" fill="#475569">GraphQL Admin API :17170</text>
  <text x="1086" y="458" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11" fill="#64748B">Rust Static Binary + SQLite</text>

  <!-- Orthogonal Links -->
  <!-- Client <-> FW -->
  <path d="M 280 407 L 494 407" fill="none" stroke="#2563EB" stroke-width="2.6" marker-end="url(#arrBlue)"/>
  <rect x="330" y="382" width="124" height="22" rx="4" fill="#FFFFFF" stroke="#93C5FD"/>
  <text x="392" y="397" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11" font-weight="700" fill="#1D4ED8">HTTP :8080</text>

  <!-- FW <-> Gateway -->
  <path d="M 622 346 L 622 294" fill="none" stroke="#059669" stroke-width="2.6" marker-end="url(#arrGreen)"/>
  <rect x="634" y="306" width="176" height="22" rx="4" fill="#FFFFFF" stroke="#86EFAC"/>
  <text x="722" y="321" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11" font-weight="700" fill="#15803D">API :8080 + LDAP :3890</text>

  <!-- FW <-> LLDAP -->
  <path d="M 746 407 L 958 407" fill="none" stroke="#059669" stroke-width="2.6" marker-end="url(#arrGreen)"/>
  <rect x="772" y="378" width="166" height="24" rx="4" fill="#FFFFFF" stroke="#86EFAC"/>
  <text x="855" y="394" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11" font-weight="700" fill="#15803D">LDAP :3890 / GQL :17170</text>

  <!-- PCAP badge -->
  <rect x="794" y="418" width="122" height="22" rx="4" fill="#FEF3C7" stroke="#F59E0B"/>
  <text x="855" y="433" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#92400E">Live Wire PCAP</text>

  <!-- Blocked Direct Bypass Flow -->
  <path d="M 172 468 L 172 526 L 622 526 L 622 478" fill="none" stroke="#DC2626" stroke-width="2.4" stroke-dasharray="7,5" marker-end="url(#arrRed)"/>
  <rect x="228" y="514" width="340" height="24" rx="4" fill="#FEF2F2" stroke="#DC2626"/>
  <text x="398" y="530" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#B91C1C">DROPPED: Direct Client -&gt; LLDAP :3890/:17170</text>

  <!-- Legend / Verification Footer -->
  <rect x="24" y="596" width="1232" height="100" rx="12" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.5"/>
  <text x="48" y="624" font-family="DejaVu Sans, Arial, sans-serif" font-size="14" font-weight="700" fill="#0F172A">End-to-End Verification Flow (6/6 Automated Checks)</text>
  <text x="48" y="648" font-family="DejaVu Sans, Arial, sans-serif" font-size="12.5" fill="#334155">1. Direct Client -&gt; LLDAP :3890/:17170 DROPPED   •   2. GraphQL provisions netops_admins &amp; netops_readonly; Gateway rejects bad creds (401)</text>
  <text x="48" y="668" font-family="DejaVu Sans, Arial, sans-serif" font-size="12.5" fill="#334155">3. Live LDAPv3 RBAC: readonly-auditor GET=200/POST=403; netops-admin GET=200/POST=200   •   4. GraphQL removeUserFromGroup -&gt; Instant 403</text>
  <text x="48" y="688" font-family="DejaVu Sans, Arial, sans-serif" font-size="12.5" fill="#334155">5. Gateway Audit Log confirms resets_executed=1 unchanged post-revocation   •   6. Wire PCAP proves real LDAPv3 :3890 &amp; GraphQL :17170 (wan_pkts=0)</text>
</svg>
"""


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    svg_path = OUT_DIR / "topology.svg"
    png_path = OUT_DIR / "topology.png"
    svg_path.write_text(SVG)
    try:
        import cairosvg
        cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), output_width=1280, output_height=720)
    except ImportError:
        import os
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            exe = next((c for c in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser") if os.path.exists(c)), None)
            b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
            page = b.new_page(viewport={"width": 1280, "height": 720})
            page.set_content(f"<html><body style='margin:0;padding:0;background:#F8FAFC'>{SVG}</body></html>")
            page.screenshot(path=str(png_path))
            b.close()
    print(f"Rendered {svg_path} and {png_path}")


if __name__ == "__main__":
    main()
