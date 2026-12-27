# Recording Walkthrough — ory/hydra v26.2.0 Zero-Trust OAuth 2.1 M2M API Gateway

## Intro CTA
Welcome to Network Technician! In this hands-on GNS3 Network Security lab, we deploy **ory/hydra v26.2.0** (**17,742+ stars**), an OpenID Certified OAuth 2.1 server, behind a segmented perimeter firewall to enforce Admin-plane isolation, scoped M2M tokens, live RFC 7662 token introspection, and instant token revocation protecting a core network API. Before we begin, check out our full networking, cloud, and cybersecurity courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Demo Flow
1. **Architecture Walkthrough (`gns3/topology.png`):** Show how `Edge-Firewall-FRR` splits Hydra's Public API (`:4444`) from its Admin API (`:4445`) so only `Core-API-Resource-Server` can invoke `/admin/oauth2/introspect`.
2. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `HYDRA_BIN=/path/to/hydra python3 scripts/setup_lab.py`.
3. **Live Verification (`python3 scripts/verify.py`):**
   - **Check 1:** Prove `Edge-Firewall-FRR` DROPS direct `NetOps-M2M-Client -> Hydra Admin :4445`.
   - **Check 2:** Mint a real OAuth 2.1 opaque access token scoped strictly to `netops:read_routes`.
   - **Check 3:** Verify `Core-API-Resource-Server` rejects missing/forged tokens (`401`) and authorizes `GET /routes` (`200 OK`) via live RFC 7662 introspection.
   - **Check 4:** Prove least-privilege scope enforcement denies `POST /flush-bgp` (`403 insufficient_scope`).
   - **Check 5:** Revoke the token via `/oauth2/revoke` and prove instant invalidation (`401 token_inactive_or_revoked`).
   - **Check 6:** Audit `captures/hydra-oauth21-dmz.pcap` showing real Public `:4444` + Admin `:4445` flows with zero WAN leakage.

## Outro CTA
Thanks for watching Network Technician! Download the portable GNS3 project, Hydra config, and automated verification suite from the demo folder, and check out our Udemy courses at https://www.udemy.com/user/ccai/ and engineering resources at https://www.techtohire.com/about.
