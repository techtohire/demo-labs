# OPNsense 26.7 Three-Zone Stateful Firewall (WAN / DMZ / LAN), DNAT & Reverse-Shell Egress Block — Recording Walkthrough

## Opening Hook & Call to Action
- Welcome viewers to this hands-on **OPNsense 26.7** three-zone stateful firewall lab powered by FreeBSD's `pf` packet filter.
- Opening reminder:
  - Check out full hands-on networking and security courses on Udemy at **https://www.udemy.com/user/ccai/**.
  - At **https://www.techtohire.com** we offer network engineering and security consulting services — submit a request anytime and we will get back to you as soon as possible (**https://www.techtohire.com/about**).

---

## Step 1 — Core Concepts & Locked Single-WAN Architecture
- Explain Stateful Inspection (`pf` state table), Destination NAT (`rdr`), 3-Zone Segmentation (`em0` LAN `10.90.10.1/24`, `em1` WAN `198.51.100.2/24`, `em2` DMZ `10.90.50.1/24`), DMZ Egress / Reverse-Shell Containment, and OPNsense evaluation order (`rdr` → interface filter rules top-down `quick` → stateful return).
- Locked single attacker WAN path: `WAN-Attacker` (`198.51.100.10/24`) connects directly to `OPNsense-FW em1` (`198.51.100.2/24`). Note why `blockpriv` and `blockbogons` are cleared on `em1` for RFC 5737 TEST-NET-2 lab routing.

---

## Step 2 — Unprotected DMZ Baseline (`s04_00` & `s04_01`)
1. On `OPNsense-FW`, verify `opnsense-version` (`OPNsense 26.7 (amd64)`), interface bindings (`em0`, `em1`, `em2`), and the permissive baseline rule on `em2`.
2. On `DMZ-WebApp` (`10.90.50.10`), prove the unprotected exposure before lockdown:
   - `nc -zv -w 3 198.51.100.10 4444` succeeds (simulated C2 reverse shell reaches WAN).
   - `nc -zv -w 3 10.90.10.10 22` succeeds (compromised DMZ pivots directly into LAN).

---

## Step 3 — Enforce 3-Zone Policy & Three-Way Proof (`s05_00`, `s05_01`, `s05_02`)
1. Display `configs/opnsense-3zone-policy.json` with `cat ... | more` and enforce via `python3 scripts/apply_opnsense_policy.py --mode enforce`.
2. Verify compiled FreeBSD `pf` rules with `pfctl -sn | grep em1` (`rdr log on em1 ... -> 10.90.50.10 port 80`) and `pfctl -sr | grep -E "on em1|on em2"`.
3. **Proof 1 (DNAT & WAN Isolation):** `WAN-Attacker` fetches `http://198.51.100.2/` (`HTTP 200 OK` from `DMZ-WebApp`), fails on `198.51.100.2:22`, and `pfctl -ss | grep 10.90.50.10` shows the live NAT state entry.
4. **Proof 2 (LAN Admin Intact):** `LAN-Admin-PC` still reaches `DMZ-WebApp:80` and `:22`.
5. **Proof 3 (DMZ Containment & Counter Discipline):** Capture `pfctl -vsr` BEFORE (`0` pkts), test `DMZ -> WAN:4444` and `DMZ -> LAN:22` (both time out), capture AFTER (`2` pkts / `120` bytes per rule, `4` total), sleep 3 seconds, and verify IDLE counters stay steady at `4` pkts.

---

## Step 4 — Live `pflog0` Troubleshooting & Surgical Rollback/Restore (`s06_00` & `s06_01`)
1. Run `pfctl -si | head -18` and live `tcpdump -n -e -ttt -i pflog0 -c 6` to identify exact matching drop rules (`rule 76` lateral LAN block, `rule 77` DMZ egress block).
2. Run `--mode rollback-dmz-egress`: prove `:4444` re-opens while LAN `:22` stays blocked; then run `--mode restore-dmz-egress` and verify `:4444` is blocked again.

---

## Step 5 — Native Light-Theme OPNsense 26.7 Web UI (`s07_00` & `s07_01`)
1. Walk through **Firewall → NAT → Destination NAT** (`/ui/firewall/d_nat`) and **Firewall → Rules** (`/ui/firewall/filter`).
2. Open **Firewall → Log Files → Live View** (`/ui/diagnostics/firewall/log`) and highlight the blue `rdr` → green `pass` (`WAN In`) → green `pass` (`DMZ Out`) pipeline alongside the red `block` rows (`BLOCK DMZ Lateral Pivot to LAN` and `BLOCK DMZ Egress / Reverse-Shell Containment`).

---

## Step 6 — Knowledge Check & Closing CTA
- Cover all 5 multiple-choice Knowledge Check questions and rationales.
- Closing reminder:
  - Full hands-on courses on Udemy: **https://www.udemy.com/user/ccai/**
  - Network engineering & security consulting: **https://www.techtohire.com** (**https://www.techtohire.com/about**) — send a request anytime and we will get back to you as soon as possible.
  - Quizzes: **https://quiz.techtohire.com** | Guides: **https://learn.techtohire.com**
