#!/usr/bin/env python3
"""Generate a SYNTHETIC OpenMetrics file for promtool backfill. All metrics are made-up lab data
for a fictional edge router (RFC5737 peer addressing). Story: edge-rtr1 uplink GigabitEthernet0/1
becomes congested ~40 min ago; utilization ramps toward saturation and output discards rise with it.
A quiet second interface and a stable BGP session are included for contrast."""
import time, random
random.seed(7)
now = int(time.time())
start = now - 7200          # 2h of history
step = 60
onset = now - 2400          # congestion begins ~40 min ago
lines = []
def emit(metric, labels, samples, mtype):
    lab = ",".join(f'{k}="{v}"' for k,v in labels.items())
    lines.append(f"# TYPE {metric} {mtype}")
    for ts, val in samples:
        lines.append(f'{metric}{{{lab}}} {val} {ts}')

# --- edge-rtr1 Gi0/1 : the congested uplink ---
util, disc = [], []
discards_total = 1200          # starting cumulative discards (counter)
for ts in range(start, now+1, step):
    if ts < onset:
        u = 0.44 + random.uniform(-0.03, 0.03)
        dinc = random.choice([0,0,0,1])        # ~idle
    else:
        frac = (ts - onset) / (now - onset)     # 0 -> 1
        u = min(0.985, 0.46 + 0.52*frac + random.uniform(-0.015,0.015))
        dinc = int(max(0, (u-0.80)*2000)) if u > 0.80 else 0   # discards kick in near saturation
    discards_total += dinc
    util.append((ts, round(u,4)))
    disc.append((ts, discards_total))
emit("interface_utilization_ratio", {"router":"edge-rtr1","interface":"GigabitEthernet0/1","role":"uplink"}, util, "gauge")
emit("interface_output_discards_total", {"router":"edge-rtr1","interface":"GigabitEthernet0/1","role":"uplink"}, disc, "counter")

# --- edge-rtr1 Gi0/0 : quiet access interface (contrast) ---
u2, d2 = [], []
dt2 = 40
for ts in range(start, now+1, step):
    u2.append((ts, round(0.19 + random.uniform(-0.02,0.02),4)))
    d2.append((ts, dt2))
emit("interface_utilization_ratio", {"router":"edge-rtr1","interface":"GigabitEthernet0/0","role":"access"}, u2, "gauge")
emit("interface_output_discards_total", {"router":"edge-rtr1","interface":"GigabitEthernet0/0","role":"access"}, d2, "counter")

# --- edge-rtr2 uplink : quiet (contrast) ---
u3, d3 = [], []
dt3 = 90
for ts in range(start, now+1, step):
    u3.append((ts, round(0.38 + random.uniform(-0.03,0.03),4)))
    d3.append((ts, dt3))
emit("interface_utilization_ratio", {"router":"edge-rtr2","interface":"GigabitEthernet0/1","role":"uplink"}, u3, "gauge")
emit("interface_output_discards_total", {"router":"edge-rtr2","interface":"GigabitEthernet0/1","role":"uplink"}, d3, "counter")

# --- BGP context: edge-rtr1 peer 203.0.113.2 stable/up (RFC5737) ---
up, pfx = [], []
for ts in range(start, now+1, step):
    up.append((ts, 1))
    pfx.append((ts, 512 + random.choice([0,0,0,1,-1])))
emit("bgp_peer_up", {"router":"edge-rtr1","peer":"203.0.113.2","asn":"64501"}, up, "gauge")
emit("bgp_peer_prefixes_received", {"router":"edge-rtr1","peer":"203.0.113.2","asn":"64501"}, pfx, "gauge")

lines.append("# EOF")
open("lab/metrics.om","w").write("\n".join(lines)+"\n")
print("wrote lab/metrics.om", len(lines), "lines; onset at", onset, "(", (now-onset)//60, "min ago )")
