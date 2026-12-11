# FreeIPA Web GUI Hands-On Lab (Isolated VM)

A safe, isolated local lab for installing, exploring, and verifying **FreeIPA** and its official **Web UI** (`/ipa/ui/`) on a supported **Fedora** virtual machine, strictly following the official FreeIPA documentation.

## What You Will Learn

- What FreeIPA is (a centralised identity management system combining 389 Directory Server / LDAP, MIT Kerberos, Dogtag PKI/CA, integrated DNS, NTP, and SSSD) and how the Web UI compares to the `ipa` CLI.
- How the Web UI works as a JavaScript single-page application over FreeIPA's JSON-RPC API, with two documented operation modes: **self-service** and **administration**.
- How authentication works in the Web UI (Kerberos first, then forms-based authentication) and how expired-password reset works.
- How to prepare an isolated Fedora VM with a static fully-qualified hostname in a reserved RFC 2606 domain (`server.ipa.test`), install `freeipa-server` and `freeipa-server-dns`, manage users and groups, and configure and test Host-Based Access Control (HBAC).

## Safety & Cost Warning

- **Zero cloud spend:** Everything runs locally inside a single isolated virtual machine.
- **Network isolation:** Do **not** expose LDAP, Kerberos, HTTP, HTTPS, DNS, or NTP ports to a public network or untrusted LAN. Attach the VM to an isolated / internal virtual switch only.
- **Non-destructive defaults:** Every write step in `cli-walkthrough.sh` defaults to `EXECUTE=0` (dry-run). `cleanup.sh` stops FreeIPA services (`ipactl stop`) without uninstalling FreeIPA or deleting your VM.
- **No secrets in git:** Copy `sample.env` to `.env` locally and never commit `.env`, keys, keytabs, or VM disk images.

## Official Platform & VM Prerequisites

Per the official [FreeIPA Quick Start Guide](https://www.freeipa.org/page/Quick_Start_Guide):

- **Supported OS:** Fedora or Red Hat Enterprise Linux (this lab uses Fedora Server / Fedora Cloud).
- **Memory:** 1.2 GB absolute minimum with a CA; **2 GB recommended** for a demo/test system (4 GB recommended for smoother installs).
- **Static FQDN:** Must not be `localhost` or `localhost6`; must be fully-qualified in a reserved RFC 2606 test domain such as `server.ipa.test` (do not use `example.com` unless you own it).
- **DNS / `/etc/hosts`:** Forward and reverse resolution must match, and `/etc/hosts` must list the FQDN first:
  ```text
  192.0.2.10 server.ipa.test server
  ```
- **Isolated virtual switch:** Attach the VM to an internal/isolated Hyper-V (or local hypervisor) switch.

> Note: The official Quick Start Guide also mentions a public demo and a Docker container option for quick evaluation, while recommending a dedicated VM on a supported platform for a full hands-on test environment.

## Lab Files

| File | Purpose |
| :--- | :--- |
| `sample.env` | Template environment variables (copy to `.env` before running) |
| `install.sh` | Sets static FQDN, installs `freeipa-server` + `freeipa-server-dns` via `dnf`, opens firewalld services, and runs `ipa-server-install` |
| `verify.sh` | Read-only check of hostname, `ipactl status`, HTTPS `/ipa/ui/`, special pages, and optional `klist` / `ipa` CLI checks |
| `cli-walkthrough.sh` | Guided `ipa` CLI walkthrough for users, groups, host groups, and HBAC rules (`EXECUTE=0` dry-run by default) |
| `cleanup.sh` | Stops FreeIPA services (`ipactl stop`) and clears local Kerberos tickets without deleting the VM |
| `.gitignore` | Prevents committing `.env`, keys, certificates, VM disks, and state files |

## Quick Start Inside Your Isolated Fedora VM

1. **Copy the lab folder** into your isolated Fedora VM and create your local `.env`:
   ```bash
   cp sample.env .env
   # Edit .env to set your VM's isolated IP address and lab-only passwords
   ```
2. **Install FreeIPA** as root:
   ```bash
   sudo bash ./install.sh
   ```
3. **Authenticate as admin and verify** the server:
   ```bash
   kinit admin
   bash ./verify.sh
   ```
4. **Open the official Web UI** from your host browser (mapping `server.ipa.test` to your isolated VM's IP):
   - Access point: `https://server.ipa.test/ipa/ui/`
   - Accept the lab CA certificate exception after verifying it is your isolated lab server.
   - Sign in using forms-based authentication as `admin` (or Kerberos if your browser is configured).
5. **Run the CLI walkthrough** (dry-run first, then opt in with `EXECUTE=1`):
   ```bash
   bash ./cli-walkthrough.sh
   EXECUTE=1 bash ./cli-walkthrough.sh
   ```
6. **Non-destructive cleanup** when finished:
   ```bash
   bash ./cleanup.sh
   ```

## Official Documentation References

- FreeIPA Home: https://www.freeipa.org/
- Documentation Index: https://www.freeipa.org/page/Documentation
- Quick Start Guide: https://www.freeipa.org/page/Quick_Start_Guide
- Web UI Documentation: https://www.freeipa.org/page/Web_UI
- Troubleshooting: https://www.freeipa.org/page/Troubleshooting
- Deployment Recommendations: https://www.freeipa.org/page/Deployment_Recommendations
- FreeIPA Latest Docs: https://freeipa.readthedocs.io/en/latest/
- Workshop Introduction: https://freeipa.readthedocs.io/en/latest/workshop/workshop.html
- Workshop Unit 1 (Server Install): https://freeipa.readthedocs.io/en/latest/workshop/1-server-install.html
- Workshop Unit 3 (User Management): https://freeipa.readthedocs.io/en/latest/workshop/3-user-management.html
- Workshop Unit 4 (HBAC): https://freeipa.readthedocs.io/en/latest/workshop/4-hbac.html
- IPA API Reference: https://freeipa.readthedocs.io/en/latest/api/index.html
- Fedora Quick Docs (FreeIPA): https://docs.fedoraproject.org/en-US/quick-docs/freeipa/
- Fedora Server Identity Management: https://docs.fedoraproject.org/en-US/fedora-server/identity-management/freeipa/
