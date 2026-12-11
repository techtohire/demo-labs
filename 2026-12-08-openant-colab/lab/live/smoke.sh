#!/usr/bin/env bash
# six live HTTP checks against the lab app on 127.0.0.1:5050 only; output saved to out/live_$1_smoke.txt
cd "$HOME/openant-lab"; U=http://127.0.0.1:5050
c() { echo "[$1] $2 $3"; curl -sS -w "  -> HTTP %{http_code}\n" -G "$U$2" --data-urlencode "$3" | python3 lab/live/short.py; }
{
c 1 /api/device "name=core-rtr-01.lab.test"
c 2 /api/device "name=core-rtr-01.lab.test' OR '1'='1"
c 3 /api/ping "host=127.0.0.1"
c 4 /api/ping "host=127.0.0.1; echo lab-marker-ok"
c 5 /api/status "name=edge-fw-01.lab.test"
c 6 /api/status "name=edge-fw-01.lab.test' OR '1'='1"
} | tee "out/live_$1_smoke.txt"
