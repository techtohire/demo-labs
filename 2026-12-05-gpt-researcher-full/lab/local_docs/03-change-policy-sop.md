# Network Change Advisory Board Standard Operating Procedure (CAB-NET-014)

- Policy ID: CAB-NET-014
- Approved Maintenance Window: 02:00 to 04:00 UTC (Sunday).
- Mandatory Pre-Change Checks: Capture BGP summary prefix counts, verify BFD session state UP on both ISP-A and ISP-B, and confirm optical RX power above -18.0 dBm.
- Mandatory Rollback Trigger: Immediate rollback if received BGP prefix count drops by more than 5 percent or packet loss exceeds 1 percent for 30 seconds.
- Required Approval: Two peer reviews plus automated config-diff audit prior to cutover.
