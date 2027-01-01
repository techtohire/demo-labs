#!/usr/bin/env python3
"""Automated verification for Build #11: BIND9 DNSSEC Cryptographic Validation + Concise RPZ + MikroTik CHR."""
import json
import sys
from pathlib import Path

EV_PATH = Path(__file__).resolve().parent.parent / "captures" / "bind9-dnssec-evidence.json"


def check(name: str, ok: bool, detail: str):
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name} — {detail}")
    return ok


def main():
    if not EV_PATH.exists():
        print(f"[FAIL] Missing evidence file: {EV_PATH}")
        sys.exit(1)
    ev = json.loads(EV_PATH.read_text(encoding="utf-8"))
    results = [
        check(
            "Baseline unprotected resolver accepted spoofed tampered.corp.test & C2 domain",
            ev.get("baseline_tampered_resolved") and ev.get("baseline_c2_http_ok"),
            f"forged_resolved={ev.get('baseline_tampered_resolved')} c2_http={ev.get('baseline_c2_http_ok')}",
        ),
        check(
            "DNSSEC valid signed zone (bank.corp.test) returned NOERROR with AD flag set",
            ev.get("dnssec_good_ad_set"),
            f"ad_flag={ev.get('dnssec_good_ad_set')}",
        ),
        check(
            "DNSSEC tampered RRSIG (tampered.corp.test) rejected with SERVFAIL while +cd proved upstream reachable",
            ev.get("dnssec_tampered_servfail") and ev.get("dnssec_cd_bypass_forged") and ev.get("delv_rtrace_pinpointed"),
            f"servfail={ev.get('dnssec_tampered_servfail')} +cd_forged={ev.get('dnssec_cd_bypass_forged')} delv={ev.get('delv_rtrace_pinpointed')}",
        ),
        check(
            "Concise RPZ blocked c2-beacon.evil.test (NXDOMAIN + log) & MikroTik CHR dropped direct :53 bypass",
            ev.get("rpz_nxdomain_blocked") and ev.get("rpz_log_hit") and ev.get("mikrotik_bypass_dropped") and ev.get("mikrotik_drop_delta", 0) > 0,
            f"rpz_nx={ev.get('rpz_nxdomain_blocked')} log={ev.get('rpz_log_hit')} mt_drops=+{ev.get('mikrotik_drop_delta', 0)}",
        ),
        check(
            "Surgical rollback restored baseline resolution & restore cleanly re-enforced DNSSEC SERVFAIL + RPZ NXDOMAIN",
            ev.get("rollback_verified") and ev.get("restore_verified"),
            f"rollback={ev.get('rollback_verified')} restore={ev.get('restore_verified')}",
        ),
    ]
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
