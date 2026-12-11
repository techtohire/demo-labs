#!/usr/bin/env bash
set -uo pipefail

# Terraform Docker Provider Lab — Lifecycle Test Suite (Checks 1-7)
# SAFETY: Only inspects or interacts with Docker resources prefixed with "tfdocker-lab-".

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TF="${REPO_ROOT}/scripts/tf.sh"

PREFIX="tfdocker-lab"
NET_NAME="${PREFIX}-net"
VOL_NAME="${PREFIX}-redis-data"
WEB_NAME="${PREFIX}-web"
DATA_NAME="${PREFIX}-data"

TOOLBOX_HTTP_IMAGE="alpine:3.21"
TOOLBOX_REDIS_IMAGE="redis:7-alpine"

export TF_IN_AUTOMATION=1

PASS_COUNT=0
FAIL_COUNT=0
TOTAL_CHECKS=7

EXPECTED_STATE_RESOURCES="$(cat <<'EOF'
docker_container.data
docker_container.web
docker_image.data
docker_image.web
docker_network.lab
docker_volume.data
EOF
)"

log() {
  printf '%s\n' "$*"
}

section() {
  printf '\n=== %s ===\n' "$*"
}

record_pass() {
  local check_name="$1"
  local detail="$2"
  PASS_COUNT=$((PASS_COUNT + 1))
  printf '[PASS] %s — %s\n' "$check_name" "$detail"
}

record_fail() {
  local check_name="$1"
  local detail="$2"
  FAIL_COUNT=$((FAIL_COUNT + 1))
  printf '[FAIL] %s — %s\n' "$check_name" "$detail"
}

list_lab_containers() {
  docker ps -a --format '{{.Names}}' | grep -E "^${PREFIX}-" || true
}

list_lab_networks() {
  docker network ls --format '{{.Name}}' | grep -E "^${PREFIX}-" || true
}

list_lab_volumes() {
  docker volume ls --format '{{.Name}}' | grep -E "^${PREFIX}-" || true
}

check_web_http() {
  local attempt out rc
  for attempt in 1 2 3 4 5; do
    out="$(docker run --rm --network "${NET_NAME}" "${TOOLBOX_HTTP_IMAGE}" \
      wget -S -T 5 -O - "http://${WEB_NAME}/" 2>&1)"
    rc=$?
    if [[ $rc -eq 0 ]] && grep -qE 'HTTP/1\.[01] 200 OK' <<< "$out" \
      && grep -Fq '<h1>Terraform Docker Provider Lab</h1>' <<< "$out" \
      && grep -Fq "${WEB_NAME}" <<< "$out"; then
      HTTP_LAST_OUT="$out"
      return 0
    fi
    sleep 1
  done
  HTTP_LAST_OUT="$out"
  return 1
}

check_redis_data() {
  local key="$1"
  local val="$2"
  local attempt ping_out set_out get_out rc
  for attempt in 1 2 3 4 5; do
    ping_out="$(docker run --rm --network "${NET_NAME}" "${TOOLBOX_REDIS_IMAGE}" \
      redis-cli -h "${DATA_NAME}" PING 2>&1)"
    rc=$?
    if [[ $rc -eq 0 ]] && [[ "$ping_out" == "PONG" ]]; then
      set_out="$(docker run --rm --network "${NET_NAME}" "${TOOLBOX_REDIS_IMAGE}" \
        redis-cli -h "${DATA_NAME}" SET "${key}" "${val}" 2>&1)"
      get_out="$(docker run --rm --network "${NET_NAME}" "${TOOLBOX_REDIS_IMAGE}" \
        redis-cli -h "${DATA_NAME}" GET "${key}" 2>&1)"
      if [[ "$set_out" == "OK" ]] && [[ "$get_out" == "$val" ]]; then
        REDIS_LAST_OUT="PING=${ping_out}, SET=${set_out}, GET=${get_out}"
        return 0
      fi
    fi
    sleep 1
  done
  REDIS_LAST_OUT="PING=${ping_out:-}, SET=${set_out:-}, GET=${get_out:-}"
  return 1
}

cd "$REPO_ROOT" || {
  echo "ERROR: Cannot cd to repo root ${REPO_ROOT}" >&2
  exit 1
}

if [[ ! -x "$TF" ]]; then
  echo "ERROR: Terraform wrapper not found or not executable at ${TF}" >&2
  exit 1
fi

log "Starting Terraform Docker Provider Lab test suite in ${REPO_ROOT}"

# ---------------------------------------------------------------------------
# Check 1: init succeeds, validate passes, fmt -check passes
# ---------------------------------------------------------------------------
section "Check 1: init, validate, fmt -check"
c1_ok=true
c1_err=""

init_out="$("$TF" init -input=false -no-color 2>&1)"
init_rc=$?
if [[ $init_rc -ne 0 ]]; then
  c1_ok=false
  c1_err+="init failed (rc=${init_rc}); "
  log "$init_out"
fi

val_out="$("$TF" validate -no-color 2>&1)"
val_rc=$?
if [[ $val_rc -ne 0 ]]; then
  c1_ok=false
  c1_err+="validate failed (rc=${val_rc}); "
  log "$val_out"
fi

fmt_out="$("$TF" fmt -check 2>&1)"
fmt_rc=$?
if [[ $fmt_rc -ne 0 ]]; then
  c1_ok=false
  c1_err+="fmt -check failed (rc=${fmt_rc}); "
  log "$fmt_out"
fi

if [[ "$c1_ok" == "true" ]]; then
  log "validate: $(printf '%s' "$val_out" | tr '\n' ' ' | sed 's/  */ /g')"
  record_pass "Check 1" "init, validate, and fmt -check all succeeded"
else
  record_fail "Check 1" "${c1_err}"
fi

# ---------------------------------------------------------------------------
# Pre-Check 2 hygiene: if a prior lab run left managed tfdocker-lab-* state,
# destroy it cleanly via Terraform so Check 2 always starts from clean state.
# ---------------------------------------------------------------------------
existing_state="$("$TF" state list 2>/dev/null || true)"
if [[ -n "$existing_state" ]]; then
  log "Pre-Check 2: tearing down existing managed lab state via terraform destroy..."
  "$TF" destroy -input=false -auto-approve -no-color >/dev/null 2>&1 || true
fi

# ---------------------------------------------------------------------------
# Check 2: Clean Docker state, apply creates 6 resources, state list, show,
#          and zero host port bindings on both containers
# ---------------------------------------------------------------------------
section "Check 2: clean state, apply, state list, show wiring, zero host ports"
c2_ok=true
c2_err=""

pre_c="$(list_lab_containers)"
pre_n="$(list_lab_networks)"
pre_v="$(list_lab_volumes)"
if [[ -n "$pre_c" || -n "$pre_n" || -n "$pre_v" ]]; then
  c2_ok=false
  c2_err+="pre-apply Docker state not clean (containers=[${pre_c}] networks=[${pre_n}] volumes=[${pre_v}]); "
fi

apply_out="$("$TF" apply -input=false -auto-approve -no-color 2>&1)"
apply_rc=$?
if [[ $apply_rc -ne 0 ]]; then
  c2_ok=false
  c2_err+="apply failed (rc=${apply_rc}); "
  log "$apply_out"
else
  apply_summary="$(grep -E '^Apply complete!' <<< "$apply_out" || true)"
  log "${apply_summary:-Apply succeeded}"
fi

state_out="$("$TF" state list 2>&1 | sort)"
log "terraform state list:"
log "$state_out"
if [[ "$state_out" != "$EXPECTED_STATE_RESOURCES" ]]; then
  c2_ok=false
  c2_err+="state list mismatch; "
fi

show_out="$("$TF" show -no-color 2>&1)"
show_rc=$?
if [[ $show_rc -ne 0 ]]; then
  c2_ok=false
  c2_err+="terraform show failed (rc=${show_rc}); "
else
  for token in \
    "APP_ENV=lab" \
    "APP_TIER=web" \
    "APP_TIER=data" \
    "DATA_TIER_HOST=${DATA_NAME}" \
    "DATA_TIER_IP=172.29.42.20" \
    "DATA_TIER_PORT=6379" \
    "REDIS_APPENDONLY=yes" \
    "LAB_NETWORK=${NET_NAME}" \
    "managed_by" \
    "terraform" \
    "app.tier" \
    "app.data_host" \
    "app.volume"; do
    if ! grep -Fq "$token" <<< "$show_out"; then
      c2_ok=false
      c2_err+="show missing wiring token '${token}'; "
    fi
  done
fi

for cname in "$WEB_NAME" "$DATA_NAME"; do
  pb="$(docker inspect --format '{{json .HostConfig.PortBindings}}' "$cname" 2>&1)"
  pb_rc=$?
  log "PortBindings (${cname}): ${pb}"
  if [[ $pb_rc -ne 0 ]] || [[ "$pb" != "{}" && "$pb" != "null" ]]; then
    c2_ok=false
    c2_err+="${cname} has non-empty PortBindings (${pb}); "
  fi
done

if [[ "$c2_ok" == "true" ]]; then
  record_pass "Check 2" "clean pre-state, 6 resources created, state/show wiring verified, zero host port bindings"
else
  record_fail "Check 2" "${c2_err}"
fi

# ---------------------------------------------------------------------------
# Check 3: Ephemeral --rm toolbox verification (HTTP 200 + Redis PING/SET/GET)
# ---------------------------------------------------------------------------
section "Check 3: ephemeral toolbox checks (HTTP web + Redis data)"
c3_ok=true
c3_err=""

HTTP_LAST_OUT=""
if check_web_http; then
  http_status="$(grep -m1 -E 'HTTP/1\.[01] [0-9]+' <<< "$HTTP_LAST_OUT" | sed 's/^[[:space:]]*//')"
  log "HTTP GET http://${WEB_NAME}/ -> ${http_status}"
else
  c3_ok=false
  c3_err+="HTTP check failed; "
  log "$HTTP_LAST_OUT"
fi

REDIS_LAST_OUT=""
if check_redis_data "tfdocker-lab:check3" "hello-terraform"; then
  log "Redis ${DATA_NAME} -> ${REDIS_LAST_OUT}"
else
  c3_ok=false
  c3_err+="Redis check failed (${REDIS_LAST_OUT}); "
fi

if [[ "$c3_ok" == "true" ]]; then
  record_pass "Check 3" "web HTTP 200 + lab HTML and Redis PING/SET/GET succeeded via ephemeral toolbox containers"
else
  record_fail "Check 3" "${c3_err}"
fi

# ---------------------------------------------------------------------------
# Check 4: Idempotency (second plan -detailed-exitcode exits 0, No changes)
# ---------------------------------------------------------------------------
section "Check 4: idempotent plan (-detailed-exitcode)"
plan_idem_out="$("$TF" plan -input=false -detailed-exitcode -no-color 2>&1)"
plan_idem_rc=$?
no_changes_line="$(grep -m1 -E 'No changes\.' <<< "$plan_idem_out" || true)"
log "plan exit code: ${plan_idem_rc}"
if [[ -n "$no_changes_line" ]]; then
  log "$no_changes_line"
fi

if [[ $plan_idem_rc -eq 0 ]] && grep -q 'No changes' <<< "$plan_idem_out"; then
  record_pass "Check 4" "second plan exited 0 and reported No changes"
else
  log "$plan_idem_out"
  record_fail "Check 4" "expected exit code 0 and 'No changes', got rc=${plan_idem_rc}"
fi

# ---------------------------------------------------------------------------
# Check 5: Live drift detection & restore
# ---------------------------------------------------------------------------
section "Check 5: live drift detection and restore"
c5_ok=true
c5_err=""

log "Mutating ${WEB_NAME} via: docker rm -f ${WEB_NAME}"
docker rm -f "$WEB_NAME" >/dev/null 2>&1

drift_plan_out="$("$TF" plan -input=false -detailed-exitcode -no-color 2>&1)"
drift_plan_rc=$?
drift_plan_line="$(grep -m1 -E '^Plan:' <<< "$drift_plan_out" || true)"
log "drift plan exit code: ${drift_plan_rc}"
if [[ -n "$drift_plan_line" ]]; then
  log "drift plan summary: ${drift_plan_line}"
else
  log "$drift_plan_out"
fi

if [[ $drift_plan_rc -ne 2 ]] || [[ -z "$drift_plan_line" ]]; then
  c5_ok=false
  c5_err+="expected drift plan exit code 2 with Plan line, got rc=${drift_plan_rc}; "
fi

restore_out="$("$TF" apply -input=false -auto-approve -no-color 2>&1)"
restore_rc=$?
if [[ $restore_rc -ne 0 ]]; then
  c5_ok=false
  c5_err+="restore apply failed (rc=${restore_rc}); "
  log "$restore_out"
else
  log "$(grep -E '^Apply complete!' <<< "$restore_out" || echo 'Restore apply complete')"
fi

HTTP_LAST_OUT=""
if check_web_http; then
  log "Post-restore HTTP GET http://${WEB_NAME}/ -> $(grep -m1 -E 'HTTP/1\.[01] [0-9]+' <<< "$HTTP_LAST_OUT" | sed 's/^[[:space:]]*//')"
else
  c5_ok=false
  c5_err+="web did not respond after restore; "
  log "$HTTP_LAST_OUT"
fi

post_restore_plan_out="$("$TF" plan -input=false -detailed-exitcode -no-color 2>&1)"
post_restore_plan_rc=$?
log "post-restore plan exit code: ${post_restore_plan_rc}"
if [[ $post_restore_plan_rc -ne 0 ]] || ! grep -q 'No changes' <<< "$post_restore_plan_out"; then
  c5_ok=false
  c5_err+="post-restore plan did not exit 0 / No changes (rc=${post_restore_plan_rc}); "
  log "$post_restore_plan_out"
fi

if [[ "$c5_ok" == "true" ]]; then
  record_pass "Check 5" "drift detected (rc=2, ${drift_plan_line}), restored via apply, web healthy, next plan clean (rc=0)"
else
  record_fail "Check 5" "${c5_err}"
fi

# ---------------------------------------------------------------------------
# Check 6: destroy removes containers, network, and volume (zero lab leftovers)
# ---------------------------------------------------------------------------
section "Check 6: destroy and post-destroy Docker verification"
c6_ok=true
c6_err=""

destroy_out="$("$TF" destroy -input=false -auto-approve -no-color 2>&1)"
destroy_rc=$?
if [[ $destroy_rc -ne 0 ]]; then
  c6_ok=false
  c6_err+="destroy failed (rc=${destroy_rc}); "
  log "$destroy_out"
else
  log "$(grep -E '^Destroy complete!' <<< "$destroy_out" || echo 'Destroy complete')"
fi

post_c="$(list_lab_containers)"
post_n="$(list_lab_networks)"
post_v="$(list_lab_volumes)"
log "Remaining ${PREFIX}-* containers: ${post_c:-none}"
log "Remaining ${PREFIX}-* networks: ${post_n:-none}"
log "Remaining ${PREFIX}-* volumes: ${post_v:-none}"

if [[ -n "$post_c" || -n "$post_n" || -n "$post_v" ]]; then
  c6_ok=false
  c6_err+="leftover lab resources after destroy (containers=[${post_c}] networks=[${post_n}] volumes=[${post_v}]); "
fi

if [[ "$c6_ok" == "true" ]]; then
  record_pass "Check 6" "destroy succeeded and zero ${PREFIX}-* containers, networks, or volumes remain"
else
  record_fail "Check 6" "${c6_err}"
fi

# ---------------------------------------------------------------------------
# Check 7: Re-apply from clean and re-verify HTTP + Redis
# ---------------------------------------------------------------------------
section "Check 7: re-apply from clean and re-verify app endpoints"
c7_ok=true
c7_err=""

reapply_out="$("$TF" apply -input=false -auto-approve -no-color 2>&1)"
reapply_rc=$?
if [[ $reapply_rc -ne 0 ]]; then
  c7_ok=false
  c7_err+="re-apply failed (rc=${reapply_rc}); "
  log "$reapply_out"
else
  log "$(grep -E '^Apply complete!' <<< "$reapply_out" || echo 'Re-apply complete')"
fi

reapply_state="$("$TF" state list 2>&1 | sort)"
if [[ "$reapply_state" != "$EXPECTED_STATE_RESOURCES" ]]; then
  c7_ok=false
  c7_err+="post-reapply state list mismatch; "
fi

HTTP_LAST_OUT=""
if check_web_http; then
  log "Re-apply HTTP GET http://${WEB_NAME}/ -> $(grep -m1 -E 'HTTP/1\.[01] [0-9]+' <<< "$HTTP_LAST_OUT" | sed 's/^[[:space:]]*//')"
else
  c7_ok=false
  c7_err+="re-apply HTTP check failed; "
  log "$HTTP_LAST_OUT"
fi

REDIS_LAST_OUT=""
if check_redis_data "tfdocker-lab:check7" "rebuilt-cleanly"; then
  log "Re-apply Redis ${DATA_NAME} -> ${REDIS_LAST_OUT}"
else
  c7_ok=false
  c7_err+="re-apply Redis check failed (${REDIS_LAST_OUT}); "
fi

if [[ "$c7_ok" == "true" ]]; then
  record_pass "Check 7" "re-apply from clean succeeded and HTTP + Redis checks passed again"
else
  record_fail "Check 7" "${c7_err}"
fi

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
section "Test Summary"
log "Passed: ${PASS_COUNT}/${TOTAL_CHECKS}"
log "Failed: ${FAIL_COUNT}/${TOTAL_CHECKS}"

if [[ $FAIL_COUNT -eq 0 && $PASS_COUNT -eq $TOTAL_CHECKS ]]; then
  log "OVERALL: PASS"
  exit 0
else
  log "OVERALL: FAIL"
  exit 1
fi
