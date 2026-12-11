#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

export NETBOX_SERVER_URL="${NETBOX_SERVER_URL:-http://127.0.0.1:8085}"
export NETBOX_API_TOKEN="${NETBOX_API_TOKEN:-0123456789abcdef0123456789abcdef01234567}"
EXPECTED_HOST="127.0.0.1"
EXPECTED_PORT="${NETBOX_PORT:-8085}"
RENDERED_CFG="${REPO_ROOT}/rendered/br01-rtr-01.cfg"

# State for automatic cleanup if Step 6 aborts early
MUTATED_VLAN20_ID=""
MUTATED_VLAN20_ORIG_DESC=""
TEMP_IP_ID=""

cleanup_mutations() {
  local exit_code=$?
  if [[ -n "${TEMP_IP_ID}" ]]; then
    echo "[cleanup] Deleting temporary NetBox IP id=${TEMP_IP_ID}..." >&2
    curl -sf -X DELETE \
      -H "Authorization: Token ${NETBOX_API_TOKEN}" \
      "${NETBOX_SERVER_URL}/api/ipam/ip-addresses/${TEMP_IP_ID}/" >/dev/null || true
    TEMP_IP_ID=""
  fi
  if [[ -n "${MUTATED_VLAN20_ID}" ]]; then
    echo "[cleanup] Restoring VLAN 20 (id=${MUTATED_VLAN20_ID}) description..." >&2
    local payload
    payload="$(python3 -c 'import json,sys; print(json.dumps({"description": sys.argv[1]}))' "${MUTATED_VLAN20_ORIG_DESC}")"
    curl -sf -X PATCH \
      -H "Authorization: Token ${NETBOX_API_TOKEN}" \
      -H "Content-Type: application/json" \
      -d "${payload}" \
      "${NETBOX_SERVER_URL}/api/ipam/vlans/${MUTATED_VLAN20_ID}/" >/dev/null || true
    MUTATED_VLAN20_ID=""
  fi
  return "${exit_code}"
}
trap cleanup_mutations EXIT

section() {
  echo
  echo "========================================================================"
  echo "$1"
  echo "========================================================================"
}

pass() {
  echo "[PASS] $1"
}

fail() {
  echo "[FAIL] $1" >&2
  exit 1
}

run_cmd() {
  printf '+'
  printf ' %q' "$@"
  printf '\n'
  "$@"
}

assert_grep() {
  local pattern="$1"
  local file="$2"
  local flags="${3:--nF}"
  printf '+ grep %s %q %q\n' "${flags}" "${pattern}" "${file}"
  if grep ${flags} -- "${pattern}" "${file}"; then
    pass "Found '${pattern}' in ${file}"
  else
    fail "Expected pattern '${pattern}' not found in ${file}"
  fi
}

assert_not_grep() {
  local pattern="$1"
  local file="$2"
  local flags="${3:--nF}"
  printf '+ ! grep %s %q %q\n' "${flags}" "${pattern}" "${file}"
  if grep ${flags} -- "${pattern}" "${file}"; then
    fail "Unexpected pattern '${pattern}' still present in ${file}"
  else
    pass "Confirmed '${pattern}' is absent from ${file}"
  fi
}

# ------------------------------------------------------------------------------
# Step 1: Stack health & port binding check
# ------------------------------------------------------------------------------
section "Step 1: Stack health & port binding check"

run_cmd docker compose ps

COMPOSE_PS_JSON="$(docker compose ps --format json)"
python3 - "${EXPECTED_HOST}" "${EXPECTED_PORT}" <<'PY' "${COMPOSE_PS_JSON}"
import json, sys

expected_host = sys.argv[1]
expected_port = int(sys.argv[2])
raw = sys.argv[3].strip()
forbidden_ports = {3000, 5514, 5678, 8088, 8090, 8099, 9095}
required_services = {"netbox", "netbox-worker", "postgres", "redis", "redis-cache"}

if not raw:
    sys.exit("FAIL: docker compose ps --format json returned empty output")

# Docker Compose v2 emits newline-delimited JSON objects (or a JSON list in older versions)
if raw.startswith("["):
    items = json.loads(raw)
else:
    items = [json.loads(line) for line in raw.splitlines() if line.strip()]

seen_services = {}
netbox_published_ok = False

for svc in items:
    name = svc.get("Service") or svc.get("Name")
    state = (svc.get("State") or "").lower()
    health = (svc.get("Health") or "").lower()
    publishers = svc.get("Publishers") or []
    seen_services[name] = (state, health)

    if state != "running":
        sys.exit(f"FAIL: service {name} state is '{state}', expected 'running'")
    if health != "healthy":
        sys.exit(f"FAIL: service {name} health is '{health}', expected 'healthy'")

    host_pubs = [p for p in publishers if p.get("PublishedPort", 0)]
    if name == "netbox":
        if not host_pubs:
            sys.exit("FAIL: netbox has no published host port")
        for p in host_pubs:
            url = p.get("URL") or ""
            pub_port = int(p.get("PublishedPort", 0))
            tgt_port = int(p.get("TargetPort", 0))
            if pub_port in forbidden_ports:
                sys.exit(f"FAIL: netbox publishes forbidden port {pub_port}")
            if url != expected_host or pub_port != expected_port or tgt_port != 8080:
                sys.exit(
                    f"FAIL: netbox unexpected port binding {url}:{pub_port}->{tgt_port}, "
                    f"expected {expected_host}:{expected_port}->8080"
                )
            netbox_published_ok = True
    else:
        if host_pubs:
            sys.exit(f"FAIL: internal service {name} must not publish host ports: {host_pubs}")

missing = required_services - set(seen_services.keys())
if missing:
    sys.exit(f"FAIL: missing required compose services: {sorted(missing)}")
if not netbox_published_ok:
    sys.exit(f"FAIL: netbox not bound to {expected_host}:{expected_port}->8080")

print(f"Verified all {len(required_services)} services running & healthy; netbox bound strictly to {expected_host}:{expected_port}->8080/tcp")
PY
pass "Docker Compose services healthy and bound strictly to ${EXPECTED_HOST}:${EXPECTED_PORT}"

echo "+ curl -sf ${NETBOX_SERVER_URL}/api/status/"
STATUS_JSON="$(curl -sf "${NETBOX_SERVER_URL}/api/status/")"
python3 - <<'PY' "${STATUS_JSON}"
import json, sys
data = json.loads(sys.argv[1])
print(json.dumps({
    "netbox-version": data.get("netbox-version"),
    "python-version": data.get("python-version"),
    "django-version": data.get("django-version"),
    "rq-workers-running": data.get("rq-workers-running"),
}, indent=2))
if not data.get("netbox-version"):
    sys.exit("FAIL: /api/status/ missing netbox-version")
PY
pass "NetBox /api/status/ returned HTTP 200"

# ------------------------------------------------------------------------------
# Step 2: Stage 1 (terraform/seed) — init, validate, apply
# ------------------------------------------------------------------------------
section "Step 2: Stage 1 (terraform/seed) — init, validate, apply"

[[ -x "${REPO_ROOT}/scripts/tf.sh" ]] || fail "scripts/tf.sh not found or not executable"

run_cmd ./scripts/tf.sh terraform/seed init -input=false
run_cmd ./scripts/tf.sh terraform/seed validate
run_cmd ./scripts/tf.sh terraform/seed apply -auto-approve -input=false
pass "Stage 1 (terraform/seed) init, validate, and apply succeeded"

# ------------------------------------------------------------------------------
# Step 3: NetBox REST API queries proving seeded objects exist
# ------------------------------------------------------------------------------
section "Step 3: NetBox REST API queries proving seeded objects exist"

echo "+ curl -sf -H 'Authorization: Token <lab-token>' '${NETBOX_SERVER_URL}/api/dcim/sites/?slug=branch-lab-01'"
SITES_JSON="$(curl -sf -H "Authorization: Token ${NETBOX_API_TOKEN}" "${NETBOX_SERVER_URL}/api/dcim/sites/?slug=branch-lab-01")"
python3 - <<'PY' "${SITES_JSON}"
import json, sys
data = json.loads(sys.argv[1])
results = data.get("results", [])
print(f"Sites count={data.get('count')}:", [(s["name"], s["slug"], s["status"]["value"]) for s in results])
assert data.get("count") == 1, f"Expected 1 site, got {data.get('count')}"
assert results[0]["name"] == "Branch-Lab-01"
assert results[0]["slug"] == "branch-lab-01"
PY
pass "Verified site Branch-Lab-01 (slug=branch-lab-01) in NetBox"

echo "+ curl -sf -H 'Authorization: Token <lab-token>' '${NETBOX_SERVER_URL}/api/ipam/vlans/?site=branch-lab-01'"
VLANS_JSON="$(curl -sf -H "Authorization: Token ${NETBOX_API_TOKEN}" "${NETBOX_SERVER_URL}/api/ipam/vlans/?site=branch-lab-01")"
python3 - <<'PY' "${VLANS_JSON}"
import json, sys
data = json.loads(sys.argv[1])
results = data.get("results", [])
summary = sorted((v["vid"], v["name"], v.get("description", "")) for v in results)
print(f"VLANs count={data.get('count')}:", summary)
assert data.get("count") == 2, f"Expected 2 VLANs, got {data.get('count')}"
vid_names = {(v["vid"], v["name"]) for v in results}
assert vid_names == {(10, "branch-mgmt"), (20, "branch-users")}, f"Unexpected VLANs: {vid_names}"
PY
pass "Verified 2 VLANs (10 branch-mgmt, 20 branch-users) in NetBox"

echo "+ curl -sf -H 'Authorization: Token <lab-token>' '${NETBOX_SERVER_URL}/api/ipam/prefixes/?site=branch-lab-01'"
PREFIXES_JSON="$(curl -sf -H "Authorization: Token ${NETBOX_API_TOKEN}" "${NETBOX_SERVER_URL}/api/ipam/prefixes/?site=branch-lab-01")"
python3 - <<'PY' "${PREFIXES_JSON}"
import json, sys
data = json.loads(sys.argv[1])
results = data.get("results", [])
summary = sorted((p["prefix"], p.get("description", ""), (p.get("vlan") or {}).get("vid")) for p in results)
print(f"Prefixes count={data.get('count')}:", summary)
assert data.get("count") == 2, f"Expected 2 prefixes, got {data.get('count')}"
prefixes = {p["prefix"] for p in results}
assert prefixes == {"192.0.2.0/24", "198.51.100.0/24"}, f"Unexpected prefixes: {prefixes}"
PY
pass "Verified 2 RFC 5737 prefixes (192.0.2.0/24, 198.51.100.0/24) in NetBox"

echo "+ curl -sf -H 'Authorization: Token <lab-token>' '${NETBOX_SERVER_URL}/api/ipam/ip-addresses/'"
IPS_JSON="$(curl -sf -H "Authorization: Token ${NETBOX_API_TOKEN}" "${NETBOX_SERVER_URL}/api/ipam/ip-addresses/")"
python3 - <<'PY' "${IPS_JSON}"
import json, sys
data = json.loads(sys.argv[1])
results = data.get("results", [])
summary = sorted((ip["address"], ip.get("dns_name", ""), ip.get("description", "")) for ip in results)
print(f"IP addresses count={data.get('count')}:")
for row in summary:
    print("  -", row)
expected = {
    "192.0.2.1/24",
    "192.0.2.10/24",
    "192.0.2.20/24",
    "198.51.100.1/24",
    "198.51.100.10/24",
}
actual = {ip["address"] for ip in results}
assert data.get("count") == 5, f"Expected 5 IP addresses, got {data.get('count')} ({sorted(actual)})"
assert actual == expected, f"Expected {sorted(expected)}, got {sorted(actual)}"
PY
pass "Verified 5 RFC 5737 IP addresses in NetBox"

echo "+ curl -sf -H 'Authorization: Token <lab-token>' '${NETBOX_SERVER_URL}/api/dcim/devices/?name=br01-rtr-01'"
DEVICES_JSON="$(curl -sf -H "Authorization: Token ${NETBOX_API_TOKEN}" "${NETBOX_SERVER_URL}/api/dcim/devices/?name=br01-rtr-01")"
python3 - <<'PY' "${DEVICES_JSON}"
import json, sys
data = json.loads(sys.argv[1])
results = data.get("results", [])
assert data.get("count") == 1, f"Expected 1 device, got {data.get('count')}"
dev = results[0]
primary_ip4 = (dev.get("primary_ip4") or {}).get("address")
print(f"Device count={data.get('count')}: name={dev['name']}, site={dev['site']['name']}, primary_ip4={primary_ip4}")
assert dev["name"] == "br01-rtr-01"
assert primary_ip4 == "192.0.2.1/24", f"Expected primary_ip4 192.0.2.1/24, got {primary_ip4}"
PY
pass "Verified router device br01-rtr-01 with primary IPv4 192.0.2.1/24 in NetBox"

echo "+ curl -sf -H 'Authorization: Token <lab-token>' '${NETBOX_SERVER_URL}/api/dcim/interfaces/?device=br01-rtr-01'"
IFACES_JSON="$(curl -sf -H "Authorization: Token ${NETBOX_API_TOKEN}" "${NETBOX_SERVER_URL}/api/dcim/interfaces/?device=br01-rtr-01")"
python3 - <<'PY' "${IFACES_JSON}"
import json, sys
data = json.loads(sys.argv[1])
results = data.get("results", [])
names = sorted(i["name"] for i in results)
print(f"Interfaces count={data.get('count')}:", names)
assert set(names) >= {"GigabitEthernet0/0", "GigabitEthernet0/1"}, f"Missing expected interfaces: {names}"
PY
pass "Verified router interfaces GigabitEthernet0/0 and GigabitEthernet0/1 in NetBox"

# ------------------------------------------------------------------------------
# Step 4: Stage 2 (terraform/render) — init, validate, apply
# ------------------------------------------------------------------------------
section "Step 4: Stage 2 (terraform/render) — init, validate, apply"

run_cmd ./scripts/tf.sh terraform/render init -input=false
run_cmd ./scripts/tf.sh terraform/render validate
run_cmd ./scripts/tf.sh terraform/render apply -auto-approve -input=false

[[ -s "${RENDERED_CFG}" ]] || fail "Expected rendered router config at ${RENDERED_CFG}, but file is missing or empty"
pass "Rendered router config exists and is non-empty: ${RENDERED_CFG}"

echo "--- Contents of ${RENDERED_CFG} ---"
cat "${RENDERED_CFG}"
echo "--- End of ${RENDERED_CFG} ---"

# ------------------------------------------------------------------------------
# Step 5: grep assertions on rendered/br01-rtr-01.cfg
# ------------------------------------------------------------------------------
section "Step 5: grep assertions on rendered/br01-rtr-01.cfg"

assert_grep "Branch-Lab-01" "${RENDERED_CFG}"
assert_grep "br01-rtr-01" "${RENDERED_CFG}"
assert_grep "vlan 10" "${RENDERED_CFG}" "-inF"
assert_grep "branch-mgmt" "${RENDERED_CFG}"
assert_grep "vlan 20" "${RENDERED_CFG}" "-inF"
assert_grep "branch-users" "${RENDERED_CFG}"
assert_grep "192.0.2.0/24" "${RENDERED_CFG}"
assert_grep "198.51.100.0/24" "${RENDERED_CFG}"
assert_grep "192.0.2.1/24" "${RENDERED_CFG}"
assert_grep "192.0.2.10/24" "${RENDERED_CFG}"
assert_grep "192.0.2.20/24" "${RENDERED_CFG}"
assert_grep "198.51.100.1/24" "${RENDERED_CFG}"
assert_grep "198.51.100.10/24" "${RENDERED_CFG}"
assert_grep "GigabitEthernet0/0" "${RENDERED_CFG}"
assert_grep "GigabitEthernet0/1" "${RENDERED_CFG}"

pass "All seeded NetBox values verified in rendered/br01-rtr-01.cfg"

# ------------------------------------------------------------------------------
# Step 6: Round-trip truth test (mutate NetBox -> re-render -> diff -> revert)
# ------------------------------------------------------------------------------
section "Step 6: Round-trip truth test (NetBox mutation -> Stage 2 re-render -> clean revert)"

BASELINE_B64="$(base64 < "${RENDERED_CFG}")"

VLAN20_INFO="$(python3 - <<'PY' "${VLANS_JSON}"
import json, sys
data = json.loads(sys.argv[1])
for v in data.get("results", []):
    if v.get("vid") == 20:
        print(f"{v['id']}\t{v.get('description', '')}")
        sys.exit(0)
sys.exit("FAIL: Could not find VLAN 20")
PY
)"
VLAN20_ID="${VLAN20_INFO%%$'\t'*}"
VLAN20_ORIG_DESC="${VLAN20_INFO#*$'\t'}"
NEW_VLAN20_DESC="Branch user access VLAN - updated in NetBox"
TEMP_IP_ADDR="198.51.100.50/24"
TEMP_IP_DNS="br01-sensor-01.users.lab.invalid"
TEMP_IP_DESC="Temporary lab sensor added directly in NetBox"

echo "1) Mutating VLAN 20 (id=${VLAN20_ID}) description directly in NetBox via PATCH..."
PATCH_PAYLOAD="$(python3 -c 'import json,sys; print(json.dumps({"description": sys.argv[1]}))' "${NEW_VLAN20_DESC}")"
echo "+ curl -sf -X PATCH -H 'Authorization: Token <lab-token>' -H 'Content-Type: application/json' -d '${PATCH_PAYLOAD}' '${NETBOX_SERVER_URL}/api/ipam/vlans/${VLAN20_ID}/'"
PATCH_RESP="$(curl -sf -X PATCH \
  -H "Authorization: Token ${NETBOX_API_TOKEN}" \
  -H "Content-Type: application/json" \
  -d "${PATCH_PAYLOAD}" \
  "${NETBOX_SERVER_URL}/api/ipam/vlans/${VLAN20_ID}/")"
MUTATED_VLAN20_ID="${VLAN20_ID}"
MUTATED_VLAN20_ORIG_DESC="${VLAN20_ORIG_DESC}"
python3 - <<'PY' "${PATCH_RESP}" "${NEW_VLAN20_DESC}"
import json, sys
resp = json.loads(sys.argv[1])
expected = sys.argv[2]
print(f"Updated VLAN {resp['vid']} ({resp['name']}) description -> {resp['description']!r}")
assert resp["description"] == expected
PY

echo "2) Adding temporary RFC 5737 IP (${TEMP_IP_ADDR} / ${TEMP_IP_DNS}) directly in NetBox via POST..."
POST_PAYLOAD="$(python3 -c 'import json,sys; print(json.dumps({"address": sys.argv[1], "status": "active", "dns_name": sys.argv[2], "description": sys.argv[3]}))' "${TEMP_IP_ADDR}" "${TEMP_IP_DNS}" "${TEMP_IP_DESC}")"
echo "+ curl -sf -X POST -H 'Authorization: Token <lab-token>' -H 'Content-Type: application/json' -d '${POST_PAYLOAD}' '${NETBOX_SERVER_URL}/api/ipam/ip-addresses/'"
POST_RESP="$(curl -sf -X POST \
  -H "Authorization: Token ${NETBOX_API_TOKEN}" \
  -H "Content-Type: application/json" \
  -d "${POST_PAYLOAD}" \
  "${NETBOX_SERVER_URL}/api/ipam/ip-addresses/")"
TEMP_IP_ID="$(python3 - <<'PY' "${POST_RESP}"
import json, sys
resp = json.loads(sys.argv[1])
print(resp["id"])
PY
)"
echo "Created temporary NetBox IP id=${TEMP_IP_ID} (${TEMP_IP_ADDR}, ${TEMP_IP_DNS})"

echo "3) Re-running Stage 2 (terraform/render) to pull updated truth from NetBox..."
run_cmd ./scripts/tf.sh terraform/render apply -auto-approve -input=false

echo "4) Asserting NetBox changes propagated into rendered/br01-rtr-01.cfg..."
assert_grep "${NEW_VLAN20_DESC}" "${RENDERED_CFG}"
assert_grep "${TEMP_IP_ADDR}" "${RENDERED_CFG}"
assert_grep "${TEMP_IP_DNS}" "${RENDERED_CFG}"

echo "5) Unified diff (baseline -> updated from NetBox):"
set +e
DIFF_OUT="$(diff -u --label "baseline/br01-rtr-01.cfg" --label "updated/br01-rtr-01.cfg" <(printf '%s' "${BASELINE_B64}" | base64 -d) "${RENDERED_CFG}")"
DIFF_RC=$?
set -e
if [[ "${DIFF_RC}" -ne 1 ]]; then
  fail "Expected diff exit code 1 (changes detected), got ${DIFF_RC}"
fi
printf '%s\n' "${DIFF_OUT}"
pass "Observed live round-trip diff in rendered/br01-rtr-01.cfg"

echo "6) Reverting temporary mutations directly in NetBox..."
echo "+ curl -sf -X DELETE -H 'Authorization: Token <lab-token>' '${NETBOX_SERVER_URL}/api/ipam/ip-addresses/${TEMP_IP_ID}/'"
curl -sf -X DELETE \
  -H "Authorization: Token ${NETBOX_API_TOKEN}" \
  "${NETBOX_SERVER_URL}/api/ipam/ip-addresses/${TEMP_IP_ID}/" >/dev/null
TEMP_IP_ID=""

REVERT_PAYLOAD="$(python3 -c 'import json,sys; print(json.dumps({"description": sys.argv[1]}))' "${VLAN20_ORIG_DESC}")"
echo "+ curl -sf -X PATCH -H 'Authorization: Token <lab-token>' -H 'Content-Type: application/json' -d '${REVERT_PAYLOAD}' '${NETBOX_SERVER_URL}/api/ipam/vlans/${VLAN20_ID}/'"
curl -sf -X PATCH \
  -H "Authorization: Token ${NETBOX_API_TOKEN}" \
  -H "Content-Type: application/json" \
  -d "${REVERT_PAYLOAD}" \
  "${NETBOX_SERVER_URL}/api/ipam/vlans/${VLAN20_ID}/" >/dev/null
MUTATED_VLAN20_ID=""
MUTATED_VLAN20_ORIG_DESC=""

echo "7) Re-running Stage 2 (terraform/render) to confirm baseline restoration..."
run_cmd ./scripts/tf.sh terraform/render apply -auto-approve -input=false

assert_not_grep "${NEW_VLAN20_DESC}" "${RENDERED_CFG}"
assert_not_grep "${TEMP_IP_ADDR}" "${RENDERED_CFG}"
assert_not_grep "${TEMP_IP_DNS}" "${RENDERED_CFG}"

if diff -u --label "baseline/br01-rtr-01.cfg" --label "restored/br01-rtr-01.cfg" <(printf '%s' "${BASELINE_B64}" | base64 -d) "${RENDERED_CFG}"; then
  pass "Rendered config restored identically to baseline after NetBox revert"
else
  fail "Rendered config did not return to baseline after NetBox revert"
fi

IPS_AFTER_JSON="$(curl -sf -H "Authorization: Token ${NETBOX_API_TOKEN}" "${NETBOX_SERVER_URL}/api/ipam/ip-addresses/")"
python3 - <<'PY' "${IPS_AFTER_JSON}"
import json, sys
data = json.loads(sys.argv[1])
assert data.get("count") == 5, f"Expected 5 IPs after revert, got {data.get('count')}"
print(f"Verified NetBox IP count restored to {data.get('count')}")
PY
pass "Round-trip truth test and clean revert verified"

section "SUMMARY: ALL 6 TEST STEPS PASSED"
echo "1. Stack health & 127.0.0.1:${EXPECTED_PORT} port binding: PASS"
echo "2. Stage 1 (terraform/seed) init/validate/apply:       PASS"
echo "3. NetBox REST API seeded object checks:               PASS"
echo "4. Stage 2 (terraform/render) init/validate/apply:     PASS"
echo "5. Rendered config grep assertions:                    PASS"
echo "6. Round-trip NetBox mutation + re-render + revert:    PASS"
