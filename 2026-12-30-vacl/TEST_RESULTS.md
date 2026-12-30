# Observed results

Validated on the exact IOSvL2, IOSv, and Alpine templates named in the README, on 2026-12-30. These are actual console and traffic observations, not simulated output.

| Check | Observation |
|---|---|
| IOSvL2 parser preflight | `vlan access-map`, `match ip address`, `action drop/forward`, and `vlan filter` accepted |
| Initial same-VLAN ICMP control | CLIENT to WEB: 3 transmitted, 3 received |
| Narrow ICMP VACL preflight | CLIENT to WEB: 3 transmitted, 0 received; unaffected peer still received 3 replies |
| Remove preflight attachment | CLIENT to WEB recovered: 3 transmitted, 3 received |
| Final service policy, CLIENT HTTP | WEB page returned |
| Final service policy, ATTACKER HTTP | curl error 28, connection timeout |
| Final service policy, CLIENT TCP 5001 | TCP-CHECK echoed by the real service |
| Final service policy, ATTACKER TCP 5001 | No application echo before timeout |
| Final service policy, ATTACKER ping | Successful replies; ICMP is not in the drop selector |
| CLIENT to REMOTE via R1 | Successful replies, TTL 63 |
| Delete access-map sequence 20 | Legitimate CLIENT HTTP timed out and same-VLAN ping lost all three probes |
| Restore sequence 20 action forward | CLIENT HTTP/ping recovered; ATTACKER HTTP remained blocked |
| ACL hit counters | Initially absent; later recording showed 3 HTTP matches and 2 TCP echo matches |

The final acceptance condition is both availability and enforcement: permitted flows recover while the selected denied flows remain denied. The repository provides intended configuration snippets; the video QA folder retains raw console evidence, command/frame comparisons, and cleanup proof.
