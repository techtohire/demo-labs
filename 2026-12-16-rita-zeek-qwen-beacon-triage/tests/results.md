# End-to-End Test Results (`rita-zeek-qwen`)

All tests were executed live inside the `demo-lab` guest VM against the running GNS3 project `rita-zeek-qwen` (real VyOS 1.5 routers, Ubuntu FRR core router, Open vSwitch Docker switch with SPAN mirror, Zeek 9.0.2, RITA v5.1.2 + ClickHouse 24.1.6, and live `qwen4-35b-a3b` LLM API). All LLM URLs and API keys are loaded strictly from `~/rita-lab/.env` (mode `600`) and redacted from all logs (`LOG_LEAKS: []` verified).

## Summary Table

Master command executed inside `demo-lab`:

```bash
bash ~/rita-lab/tests/run_e2e_tests.sh
```

| Test Script | Result | Duration | Checks |
| :--- | :---: | :---: | :---: |
| `test_01_topology.sh` | **PASS** | 28s | 8 passed, 0 failed |
| `test_02_mirror_zeek.sh` | **PASS** | 3s | 5 passed, 0 failed |
| `test_03_rita_scoring.sh` | **PASS** | 26s | 4 passed, 0 failed |
| `test_04_triage_apply_verify_rollback.sh` | **PASS** | 230s | 8 passed, 0 failed |
| **Overall (`run_e2e_tests.sh`)** | **PASS (exit 0)** | **4m 51s** | **25 passed, 0 failed** |

- Full E2E run timestamp (UTC): `20261216T074410Z`
- Log directory inside `demo-lab`: `/home/demo/rita-lab/tests/logs/e2e_20261216T074410Z`
- Follow-up clean re-run of `test_01_topology.sh` and `test_02_mirror_zeek.sh` after minor `printf --` and VyOS BGP CLI display polish confirmed verbatim `ovs-vsctl list mirror` and `show bgp ipv4 unicast` outputs (`8 passed, 0 failed` and `5 passed, 0 failed`).

---

## Test 01: GNS3 Topology, Routing (OSPF/eBGP), DNS & HTTP Reachability

Command executed inside `demo-lab`:

```bash
bash ~/rita-lab/tests/test_01_topology.sh
```

Observed output:

```text
=== Test 01: GNS3 Topology, Routing (OSPF/eBGP), DNS & HTTP Reachability ===
[INFO] Checking GNS3 project 'rita-zeek-qwen' and node states via GNS3 REST API...
Project: rita-zeek-qwen (status=opened, nodes=9)
  nat0       type=nat        status=started
  sensor     type=qemu       status=started
  ovs-br1    type=docker     status=started
  vyos-r1    type=qemu       status=started
  frr-core   type=qemu       status=started
  vyos-r2    type=qemu       status=started
  wkstn1     type=qemu       status=started
  wkstn2     type=qemu       status=started
  c2srv      type=qemu       status=started
[PASS] GNS3 project 'rita-zeek-qwen' has all 9 nodes started
[PASS] SSH to sensor (192.168.122.x) succeeded (hostname=sensor)
[INFO] Checking vyos-r1 (10.20.0.1) OSPF neighbor & routing table...
--- vyos-r1: show ip ospf neighbor ---

Neighbor ID     Pri State           Up Time         Dead Time Address         Interface                        RXmtL RqstL DBsmL
10.255.0.2        1 Full/Backup     30m53s            35.733s 10.12.0.2       eth1:10.12.0.1                       0     0     0

--- vyos-r1: show ip route 198.51.100.0/24 ---

Routing entry for 198.51.100.0/24
  Known via "ospf", distance 110, metric 20, best
  Last update 00:30:40 ago
  Flags: Selected 
  Status: Installed 
  * 10.12.0.2, via eth1, weight 1
[PASS] vyos-r1 OSPF neighbor FULL with frr-core and learned 198.51.100.0/24
[INFO] Checking frr-core (10.12.0.2) OSPF neighbor & eBGP summary...
--- frr-core: show ip ospf neighbor ---

Neighbor ID     Pri State           Up Time         Dead Time Address         Interface                        RXmtL RqstL DBsmL
10.255.0.1        1 Full/DR         30m57s            32.885s 10.12.0.1       eth0:10.12.0.2                       0     0     0

--- frr-core: show bgp summary ---

IPv4 Unicast Summary (VRF default):
BGP router identifier 10.255.0.2, local AS number 65001 vrf-id 0
BGP table version 7
RIB entries 13, using 2496 bytes of memory
Peers 1, using 724 KiB of memory

Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
10.23.0.2       4      65002        40        47        0    0    0 00:30:45            2        7 vyos-r2 AS 65002

Total number of neighbors 1
[PASS] frr-core OSPF FULL and eBGP Established with vyos-r2 (10.23.0.2 AS 65002)
[INFO] Checking vyos-r2 (10.23.0.2) eBGP summary & advertised prefix 198.51.100.0/24...
--- vyos-r2: show bgp summary ---

IPv4 Unicast Summary:
BGP router identifier 10.255.0.3, local AS number 65002 VRF default vrf-id 0
BGP table version 7
RIB entries 7, using 1120 bytes of memory
Peers 1, using 30 KiB of memory

Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
10.23.0.1       4      65001        47        40        7    0    0 00:30:51            5        7 eBGP peer frr-core

Total number of neighbors 1
--- vyos-r2: show bgp ipv4 unicast ---

     Network          Next Hop            Metric LocPrf Weight Path
 *>  10.12.0.0/30     10.23.0.1                0             0 65001 ?
 *>  10.20.0.0/24     10.23.0.1               11             0 65001 ?
 *>  10.23.0.0/30     10.23.0.1                0             0 65001 ?
 *>  10.255.0.1/32    10.23.0.1               10             0 65001 ?
 *>  10.255.0.2/32    10.23.0.1                0             0 65001 i
 *>  10.255.0.3/32    0.0.0.0                  0         32768 i
 *>  198.51.100.0/24  0.0.0.0                  0         32768 i

Displayed 7 routes and 7 total paths
[PASS] vyos-r2 eBGP Established with frr-core (AS 65001) and advertising 198.51.100.0/24
[INFO] Testing DNS & HTTP reachability from wkstn1 (10.20.0.10) to all 3 c2srv RFC 5737 IPs...
DNS cdn-sync.telemetry-lab.example -> 198.51.100.10
DNS portal.corp-lab.example        -> 198.51.100.20
DNS updates.corp-lab.example       -> 198.51.100.30
HTTP 198.51.100.10:8080 (cdn-sync) = 200
HTTP 198.51.100.20:80   (portal)   = 200
HTTP 198.51.100.30:80   (updates)  = 200
[PASS] wkstn1 resolved all 3 lab FQDNs and received HTTP 200 from all 3 RFC 5737 vhosts
[INFO] Testing DNS & HTTP reachability from wkstn2 (10.20.0.20) to all 3 c2srv RFC 5737 IPs...
DNS cdn-sync.telemetry-lab.example -> 198.51.100.10
DNS portal.corp-lab.example        -> 198.51.100.20
DNS updates.corp-lab.example       -> 198.51.100.30
HTTP 198.51.100.10:8080 (cdn-sync) = 200
HTTP 198.51.100.20:80   (portal)   = 200
HTTP 198.51.100.30:80   (updates)  = 200
[PASS] wkstn2 resolved all 3 lab FQDNs and received HTTP 200 from all 3 RFC 5737 vhosts
[INFO] Checking systemd services on wkstn1, wkstn2, and c2srv...
  10.20.0.10     lab-beacon.service           active
  10.20.0.10     lab-normal.service           active
  10.20.0.20     lab-benign-periodic.service  active
  10.20.0.20     lab-normal.service           active
  198.51.100.20  nginx                        active
  198.51.100.20  dnsmasq                      active
[PASS] All traffic generator and server systemd services are active

--- test_01_topology Summary: 8 passed, 0 failed ---
```

---

## Test 02: OVS SPAN Mirror & Zeek Live Capture Verification

Command executed inside `demo-lab`:

```bash
bash ~/rita-lab/tests/test_02_mirror_zeek.sh
```

Observed output:

```text
=== Test 02: OVS SPAN Mirror & Zeek Live Capture Verification ===
[INFO] Inspecting real Open vSwitch mirror on ovs-br1...
--- ovs-br1: ovs-vsctl list mirror ---
_uuid               : f6528e0c-1184-4abd-9dd4-100fdfc74e73
external_ids        : {}
name                : zeek-span
output_port         : 135b1fad-b6ec-4b46-8a37-7ebc294f2d66
output_vlan         : []
select_all          : false
select_dst_port     : [e3c56d98-44d9-4a70-9f0d-9497c59c16fc, f37a445d-f6e8-4ce4-806e-be0cb7d8355b]
select_src_port     : [e3c56d98-44d9-4a70-9f0d-9497c59c16fc, f37a445d-f6e8-4ce4-806e-be0cb7d8355b]
select_vlan         : []
snaplen             : []
statistics          : {tx_bytes=6614380, tx_packets=41594}
[PASS] Real OVS mirror is active on ovs-br1 (select_src_port, select_dst_port, output_port populated)
[INFO] Checking sensor eth2 interface state and running Zeek process...
--- ip -br link show eth2 ---
eth2             UP             0c:42:00:00:20:02 <BROADCAST,MULTICAST,PROMISC,UP,LOWER_UP> 
--- ip addr show eth2 ---
4: eth2: <BROADCAST,MULTICAST,PROMISC,UP,LOWER_UP> mtu 1500 qdisc fq_codel state UP group default qlen 1000
    link/ether 0c:42:00:00:20:02 brd ff:ff:ff:ff:ff:ff
    altname enp0s5
--- Zeek process / service ---
active
7179 /opt/zeek/bin/zeek -C -i eth2 /etc/zeek-lab/local.zeek
[PASS] sensor eth2 is UP in PROMISC mode with no IPv4 address
[PASS] Zeek is running on sensor eth2
[INFO] Checking Zeek conn.log, http.log, dns.log in /var/log/zeek-lab/live...
  conn_beacon_wkstn1_to_10     = 397
  conn_benign_wkstn2_to_30     = 306
  conn_normal_to_20            = 4240
  http_beacon_checkin          = 356
  http_benign_updates          = 307
  http_normal_portal           = 816
  dns_cdn_sync                 = 196
  dns_updates                  = 181
  dns_portal                   = 312
[PASS] Zeek conn.log, http.log, and dns.log contain beacon, benign periodic, and normal traffic
[PASS] sensor ~/rita-lab/.env exists with strict permissions (600)

--- test_02_mirror_zeek Summary: 5 passed, 0 failed ---
```

---

## Test 03: RITA v5 ClickHouse Import & Beacon Scoring Verification

Command executed inside `demo-lab`:

```bash
bash ~/rita-lab/tests/test_03_rita_scoring.sh
```

Observed output (from `e2e_20261216T074410Z`):

```text
=== Test 03: RITA v5 ClickHouse Import & Beacon Scoring Verification ===
[INFO] Checking RITA v5 ClickHouse container on sensor...
NAMES             IMAGE                                  STATUS
rita-clickhouse   clickhouse/clickhouse-server:24.1.6    Up 23 minutes (healthy)
rita-syslog-ng    lscr.io/linuxserver/syslog-ng:latest   Up 23 minutes
[PASS] RITA v5 ClickHouse container is running on sensor
[INFO] Running ~/rita-lab/sensor/rita_import.sh for dataset 'branch_lab'...
[rita_import] Taking clean snapshot of live Zeek logs...
[rita_import] Snapshot directory: /var/log/zeek-lab/snapshots/20261216T074442Z
total 1.5M
-rw-r--r-- 1 root root 130K Dec 16 07:44 conn.log
-rw-r--r-- 1 root root 1.2M Dec 16 07:44 dns.log
-rw-r--r-- 1 root root  59K Dec 16 07:44 files.log
-rw-r--r-- 1 root root  93K Dec 16 07:44 http.log
[rita_import] Importing into RITA v5 dataset 'branch_lab'...
2026-12-16T07:44:56Z INF Finished Analysis! elapsed_time=1.182699772s
2026-12-16T07:44:56Z INF Finished Import! elapsed_time=12.2s
[rita_import] RITA v5 summary for dataset 'branch_lab':
Viewing database: branch_lab
Severity,Source IP,Destination IP,FQDN,Beacon Score,Strobe,Total Duration,Long Connection Score,Subdomains,C2 Over DNS Score,Threat Intel,Prevalence,First Seen,Missing Host Header,Connection Count,Total Bytes,Port:Proto:Service,Modifiers
Critical,10.20.0.20,::,updates.corp-lab.example,1,false,3.190503,0,0,0,false,1,24 minutes ago,false,76,141174,"80:tcp:http","mime_type_mismatch:76,rare_signature:Debian APT-HTTP/1.3 (2.7.14)"
High,10.20.0.10,::,cdn-sync.telemetry-lab.example:8080,1,false,3.8241280000000004,0,0,0,false,1,24 minutes ago,false,86,82272,"8080:tcp:http","rare_signature:SyncAgent/0.1"
Low,10.20.0.20,::,portal.corp-lab.example,0.655,false,5.142819999999997,0,0,0,false,1,24 minutes ago,false,106,1305062,"80:tcp:http","rare_signature:Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
Low,10.20.0.10,::,portal.corp-lab.example,0.654,false,4.896527000000002,0,0,0,false,1,24 minutes ago,false,97,1218556,"80:tcp:http","rare_signature:Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
[PASS] rita_import.sh succeeded for dataset 'branch_lab'
[INFO] Running ~/rita-lab/sensor/rita_export.py -> /tmp/e2e_rita_export.json...
[rita_export] Wrote 4 candidates to /tmp/e2e_rita_export.json
[PASS] rita_export.py succeeded and wrote /tmp/e2e_rita_export.json
[INFO] Validating RITA v5 beacon scores for 10.20.0.10->198.51.100.10 and 10.20.0.20->198.51.100.30...
Total exported candidates: 4
  10.20.0.10      -> 198.51.100.10    score=1.0000  conns=86  http_hosts=['cdn-sync.telemetry-lab.example:8080']
  10.20.0.20      -> 198.51.100.30    score=1.0000  conns=76  http_hosts=['updates.corp-lab.example']
  10.20.0.20      -> 198.51.100.20    score=0.6550  conns=106  http_hosts=['portal.corp-lab.example']
  10.20.0.10      -> 198.51.100.20    score=0.6540  conns=97  http_hosts=['portal.corp-lab.example']
OK: simulated_beacon 10.20.0.10 -> 198.51.100.10 scored 1.0000
OK: benign_periodic_control 10.20.0.20 -> 198.51.100.30 scored 1.0000
[PASS] RITA v5 produced non-zero beacon scores for both 10.20.0.10->198.51.100.10 and 10.20.0.20->198.51.100.30

--- test_03_rita_scoring Summary: 4 passed, 0 failed ---
```

Notably, over the 24-minute capture window RITA v5 assigned a perfect `1.0000` beacon score to **both** the simulated C2 beacon (`10.20.0.10 -> 198.51.100.10`, `High`) and the benign periodic APT control (`10.20.0.20 -> 198.51.100.30`, `Critical`, ranked #1 by RITA due to `mime_type_mismatch:76`), demonstrating why statistical beacon scoring alone cannot separate malicious check-ins from legitimate scheduled jobs.

---

## Test 04: Live AI Triage (`qwen4-35b-a3b`), VyOS 1.5 Apply, Verify & Rollback

Command executed inside `demo-lab`:

```bash
bash ~/rita-lab/tests/test_04_triage_apply_verify_rollback.sh
```

Observed output (from `e2e_20261216T074410Z`, strictly redacted):

### 4.1 LLM Healthcheck & Live Triage (`qwen4-35b-a3b`, `enable_thinking=false`)

- Latency: `52.73s` (`5,455` prompt tokens / `1,774` completion tokens)
- Verdicts returned:
  - `10.20.0.10 -> 198.51.100.10` (`cdn-sync.telemetry-lab.example:8080`): **`LIKELY_BEACON`**, `conf=0.95`, `mitre=T1071.001`, VyOS 1.5 validation: `VALID (rule 100)`
  - `10.20.0.20 -> 198.51.100.30` (`updates.corp-lab.example`): **`BENIGN_PERIODIC`**, `conf=0.92`, `mitre=NONE`, `proposed_vyos_commands=[]` — correctly overrode RITA's #1 `Critical` (`1.0000`) score using `Debian APT-HTTP/1.3 (2.7.14)` and `/dists/noble/InRelease`
  - `10.20.0.20 -> 198.51.100.20` (`portal.corp-lab.example`): **`BENIGN_PERIODIC`**, `conf=0.88`, `mitre=NONE`, `proposed_vyos_commands=[]`
  - `10.20.0.10 -> 198.51.100.20` (`portal.corp-lab.example`): **`BENIGN_PERIODIC`**, `conf=0.87`, `mitre=NONE`, `proposed_vyos_commands=[]`
- Exact LLM-proposed VyOS 1.5 commands (passed `models.py` syntax validation with 0 warnings):
  ```text
  set firewall ipv4 forward filter rule 100 action drop
  set firewall ipv4 forward filter rule 100 description 'C2 beacon: 10.20.0.10 to 198.51.100.10 SyncAgent checkin'
  set firewall ipv4 forward filter rule 100 source address 10.20.0.10
  set firewall ipv4 forward filter rule 100 destination address 198.51.100.10
  set firewall ipv4 forward filter rule 100 log
  ```
- Honest LLM quirks / limitations observed in this run:
  1. Model wrapped its JSON payload in markdown code fences (` ```json `) despite the strict-JSON prompt instruction (detected and logged by `parse_llm_verdicts` in `parse_notes`).
  2. The two normal intranet portal flows (`portal.corp-lab.example`) were assigned the `BENIGN_PERIODIC` enum label because the schema only provides three verdict choices (`LIKELY_BEACON`, `BENIGN_PERIODIC`, `NEEDS_REVIEW`), even though the model's reasoning accurately stated they were normal non-periodic web browsing with high interval variance (`MAD 10.609s` / `11.912s`).
  3. On `10.20.0.10 -> 198.51.100.10`, the model cited `12 S0 (SYN-SENT)` connection states as "rapid reconnection attempts" (in fact those `S0` records in the cumulative live Zeek log came from the prior containment verification run).

### 4.2 Approval, Apply & Post-Containment Verification on `vyos-r1`

```text
[PASS] Containment rule 100 applied and committed on vyos-r1
[INFO] Running triage.py verify (samples fresh Zeek logs and checks VyOS firewall counters)...
Verification window started (50s): rule 100 baseline = 3 pkts / 180 bytes;
sampling fresh Zeek logs in /var/log/zeek-lab/live...

  Check                             Observed Telemetry                Status
  vyos-r1 rule 100 counters         3 -> 14 pkts (+11), 180 -> 840    PASS
                                    bytes (+660)
  Beacon (10.20.0.10 ->             conn_states={'S0': 3},            BLOCKED
  198.51.100.10)                    failed=3, SF=0, HTTP 200=0
  Normal portal (* ->               conn_states={'SF': 13}, SF=13,    ALLOW OK
  198.51.100.20)                    HTTP 200=9
  Benign periodic (* ->             conn_states={'SF': 3}, SF=3,      ALLOW OK
  198.51.100.30)                    HTTP 200=3
[PASS] triage.py verify confirmed beacon blocked while normal + benign periodic traffic continue
```

Independent `vyos-r1` config/counter snapshot & live HTTP probe from `wkstn1` and `wkstn2` during containment:

```text
--- vyos-r1 firewall config ---
set firewall ipv4 forward filter default-action 'accept'
set firewall ipv4 forward filter rule 10 action 'accept'
set firewall ipv4 forward filter rule 10 description 'Baseline allow established and related flows'
set firewall ipv4 forward filter rule 10 state 'established'
set firewall ipv4 forward filter rule 10 state 'related'
set firewall ipv4 forward filter rule 100 action 'drop'
set firewall ipv4 forward filter rule 100 description 'C2 beacon: 10.20.0.10 to 198.51.100.10 SyncAgent checkin'
set firewall ipv4 forward filter rule 100 destination address '198.51.100.10'
set firewall ipv4 forward filter rule 100 log
set firewall ipv4 forward filter rule 100 source address '10.20.0.10'

--- vyos-r1 firewall counters ---
Rule     Action    Protocol      Packets    Bytes  Conditions
-------  --------  ----------  ---------  -------  ----------------------------------------------------------------------------
10       accept    all              1236   152182  ct state { established, related }  accept
100      drop      all                15      900  ip daddr 198.51.100.10 ip saddr 10.20.0.10  prefix "[ipv4-FWD-filter-100-D]"
default  accept    all                25     1528  accept comment "FWD-filter default-action accept"

During containment:
  wkstn1 -> 198.51.100.10:8080 (beacon)          = 000BLOCKED
  wkstn1 -> 198.51.100.20:80   (normal portal)   = 200
  wkstn2 -> 198.51.100.30:80   (benign periodic) = 200
[PASS] Independent probe confirmed vyos-r1 drops beacon while normal portal & benign periodic control return HTTP 200
```

### 4.3 Rollback & Post-Rollback Restore Verification

```text
[INFO] Running triage.py rollback --verify-restore on vyos-r1 (rule 100)...
Removed containment rule 100, committed, and saved on vyos-r1.

Rule     Action    Protocol      Packets    Bytes  Conditions
10       accept    all                58    23724  ct state { established, related }  accept
default  accept    all                 5      304  accept comment "FWD-filter default-action accept"

Verifying connectivity restore over 30s in /var/log/zeek-lab/live...
Restore check (10.20.0.10 -> 198.51.100.10): SF=2, HTTP 200=2, states={'SF': 2}
[PASS] Containment rule 100 rolled back cleanly on vyos-r1
[INFO] Verifying beacon connectivity resumes cleanly after rollback...
After rollback: wkstn1 -> 198.51.100.10:8080 = 200
[PASS] Beacon resumed cleanly (HTTP 200) after rollback; lab is ready for demo

--- test_04_triage_apply_verify_rollback Summary: 8 passed, 0 failed ---
```

## Secret & Hygiene Audit

- Checked all generated logs in `/home/demo/rita-lab/tests/logs/e2e_20261216T074410Z/*.log` against `LLM_BASE_URL`, its hostname, and `LLM_API_KEY` from `~/rita-lab/.env`: **`LOG_LEAKS: []`**.
- `sensor:~/rita-lab/.env` permissions verified as `600`.
- Post-test state: GNS3 project `rita-zeek-qwen` running cleanly with all 9 nodes started, OVS mirror `zeek-span` active, Zeek capturing on `eth2`, traffic generators active, and `vyos-r1` rolled back to baseline (`rule 10` + `default accept`) ready for demo.
