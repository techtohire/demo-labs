#!/bin/bash
# End-to-end lab health checks. Exit code = number of FAILING checks.
ROOT=~/oi-lab; DIG="$ROOT/bin/dig"; fail=0
echo "== Lab health checks =="
# 1) DNS: web.lab.test must resolve to 127.0.0.1 via lab resolver on 5353
a=$("$DIG" +short -p 5353 @127.0.0.1 web.lab.test 2>/dev/null | head -1)
if [ "$a" = "127.0.0.1" ]; then echo "PASS 1 DNS      web.lab.test -> $a"; else echo "FAIL 1 DNS      web.lab.test -> ${a:-<none>} (want 127.0.0.1)"; fail=$((fail+1)); fi
# 2) Backend app must listen on contract port 9101
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 http://127.0.0.1:9101/healthz 2>/dev/null)
if [ "$code" = "200" ]; then echo "PASS 2 APP      http://127.0.0.1:9101/healthz -> 200"; else echo "FAIL 2 APP      http://127.0.0.1:9101/healthz -> ${code:-conn-refused} (want 200)"; fail=$((fail+1)); fi
# 3) Proxy end-to-end must return 200 (upstream wired to live app)
body=$(curl -sk --max-time 4 https://127.0.0.1:8443/healthz 2>/dev/null)
code=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 4 https://127.0.0.1:8443/healthz 2>/dev/null)
if [ "$code" = "200" ] && [ "$body" = "ok" ]; then echo "PASS 3 PROXY    https://127.0.0.1:8443/healthz -> 200 ok"; else echo "FAIL 3 PROXY    https://127.0.0.1:8443/healthz -> ${code:-conn} '${body}' (want 200 ok)"; fail=$((fail+1)); fi
# 4) TLS cert on 8443 must be valid now AND have SAN web.lab.test
cert=$(echo | openssl s_client -connect 127.0.0.1:8443 -servername web.lab.test 2>/dev/null </dev/null | openssl x509 2>/dev/null)
san=$(echo "$cert" | openssl x509 -noout -ext subjectAltName 2>/dev/null | grep -o 'web.lab.test')
if echo "$cert" | openssl x509 -checkend 0 >/dev/null 2>&1 && [ "$san" = "web.lab.test" ]; then
  echo "PASS 4 TLS      cert valid + SAN web.lab.test"; else
  nd=$(echo "$cert" | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2)
  echo "FAIL 4 TLS      cert invalid (SAN='${san:-missing}', notAfter='${nd:-?}')"; fail=$((fail+1)); fi
echo "== FAILING: $fail / 4 =="
exit $fail
