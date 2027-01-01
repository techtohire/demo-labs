# Recording Walkthrough — Cisco pyATS 26.11 & Genie Pre/Post-Change Operational Diff Lab

## Opening CTA
Welcome viewers and remind them to check out hands-on networking and automation courses on Udemy at https://www.udemy.com/user/ccai/, and mention that at https://techtohire.com (https://www.techtohire.com/about) we offer consulting services — send a request if you need help and we will get back to you as soon as possible.

## Step-by-Step Walkthrough
1. **Core Concepts Flowchart:** Why ping-only maintenance verification misses silent redundancy loss; pyATS testbed YAML + Unicon SSH; Genie `learn` Ops structured models; `genie.utils.diff.Diff` with `VOLATILE_EXCLUDES` (including `area_scope_lsa_cksum_sum` after adjacency bounce); CI/CD exit-code gating (`rc=1` FAIL vs `rc=0` PASS).
2. **Config Files Walkthrough:** Walk line-by-line through `configs/testbed.yaml`, `scripts/change_gate.py`, and `configs/core2-change-and-rollback.ios`.
3. **Baseline & Golden Pre-Change Snapshot (`clip_s04_00`, `clip_s04_01`):** Verify Cisco IOSv `15.9(3)M12`, 2 `FULL` OSPF neighbors & 2-way ECMP on `Dist-1`, `0%` ping loss (`2.78 ms` avg), and capture golden `genie learn ospf routing` snapshots over SSHv2 (honestly noting Cisco IOSv full Ops learning vs Arista EOS Ops limitation).
4. **Silent 1-Line Bug & Automated Gate FAIL (`clip_s05_00`, `clip_s05_01`):** Apply `passive-interface GigabitEthernet0/1` on `Core-2`. Show `Host-A -> Host-B` ping STILL passes `0%` loss (`2.92 ms` avg) while `Dist-1` neighbor `Dead Time` drops and `change_gate.py` returns **`FAIL (exit code 1)`** pinpointing both the missing OSPF neighbor and lost ECMP next-hop.
5. **Live Troubleshooting & 1-Line Rollback (`clip_s06_00`, `clip_s06_01`):** Isolate `No Hellos (Passive interface)` on `Core-2` and single-path routing on `Dist-1`, apply `no passive-interface GigabitEthernet0/1`, re-run `genie learn` + `change_gate.py`, and confirm **`PASS (exit code 0)`** with 2-way ECMP restored.
6. **Light-Theme Change-Gate Diff Portal (`clip_s07_00`, `clip_s07_01`):** Review RED FAIL structured OSPF + Routing diffs alongside GREEN PASS rollback parity.
7. **Knowledge Check (5 Questions) & Closing CTA:** Present 5 multiple-choice questions and close with Udemy (`https://www.udemy.com/user/ccai/`) and TechToHire consulting (`https://techtohire.com` / `https://www.techtohire.com/about`).
