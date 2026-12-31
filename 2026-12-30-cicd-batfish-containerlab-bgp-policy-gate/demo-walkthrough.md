# Demo Walkthrough: Automated CI/CD BGP Policy Merge Gate with Batfish, Containerlab Arista cEOS & Gitea

## Opening Reminder (Intro)
- Welcome viewers to this hands-on Network CI/CD Masterclass.
- Invite viewers to check out hands-on Udemy classes at https://www.udemy.com/user/ccai/ and mention that at https://techtohire.com we offer consulting services (submit a request at https://www.techtohire.com/about and we will get back to you as soon as possible).

## Chapter Flow
1. **Scene 0 — Hook & Value Proposition:** Why syntax checks pass a broken `/25` prefix-list typo that causes a production BGP outage, and how a mathematical Batfish CI/CD merge gate blocks it before touching a live router.
2. **Scene 1 — Core Concepts Flowchart:** Containerlab Digital Twin, Batfish Control-Plane Modeling, `testRoutePolicies()` & `differentialReachability()`, Gitea Pull Request Merge Gates, and `git revert` Audited Rollback.
3. **Scene 2 — Topology & 1-Hop-at-a-Time Packet Walks:** 5-node multi-vendor fabric (`Branch-App -> Core-1 [Arista cEOS] -> Border-1 [Arista cEOS] -> ISP-Peer [FRR] -> WAN-User`), walking through the broken `/25` outage simulation vs fixed `/24` deployment.
4. **Scene 3 — Config Files & Syntax Walkthrough:** Line-by-line review of `configs/topology.clab.yml`, `configs/border-1.cfg` (`PL-EXPORT-ISP` & `RM-TO-ISP`), and `scripts/validate_batfish.py`.
5. **Scene 4 — Live Baseline Proof:** Real Containerlab `ceos:4.37.0F` + FRR eBGP sessions Established, ISP-Peer BGP RIB holding `10.50.10.0/24`, and `WAN-User` pinging `Branch-App` at `0%` loss.
6. **Scene 5 — Broken PR Caught RED:** Submit PR #1 with a single `/25` prefix-list typo -> Batfish CI gate fails RED (`Action=DENY` + `NO_ROUTE` differential regression) and blocks the merge while live `WAN-User` traffic stays at `0%` loss!
7. **Scene 6 — Fix to GREEN, Live Deploy & `git revert` Rollback:** Fix `PL-EXPORT-ISP` to preserve `10.50.10.0/24` and add `10.50.20.0/24` -> Batfish gate passes GREEN (4/4 assertions) -> deploy live to Arista cEOS -> verify both `/24` prefixes in ISP-Peer RIB -> prove clean `git revert` rollback!
8. **Scene 7 — Light-Theme Gitea Pull Request #1 Walkthrough:** Show the exact RED failure comment and commit status followed by the GREEN pass comment and merge into `main`.
9. **Scene 8 — 5-Question Knowledge Check Quiz**
10. **Scene 9 — Closing Summary & CTAs:** Check out Udemy classes at https://www.udemy.com/user/ccai/ and reach out for consulting services at https://techtohire.com (https://www.techtohire.com/about).
