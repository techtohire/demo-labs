#!/usr/bin/env bash
# configs/push_cis_audit.sh — Sample Ephemeral SecOps CIS Compliance Push Script for Prometheus Pushgateway
set -euo pipefail
PUSHGATEWAY="${PUSHGATEWAY:-http://172.16.57.10:9091}"
INSTANCE="${INSTANCE:-dmz-web-01}"
CIS_FAILED="${CIS_FAILED:-3}"
CERT_DAYS="${CERT_DAYS:-42}"

cat <<EOF | curl -sS --data-binary @- -X PUT "${PUSHGATEWAY}/metrics/job/cis_audit/instance/${INSTANCE}"
# HELP secops_cis_failed_controls Number of failed CIS benchmark security controls.
# TYPE secops_cis_failed_controls gauge
secops_cis_failed_controls{env="dmz"} ${CIS_FAILED}
# HELP secops_cert_days_remaining Days remaining before TLS certificate expiration.
# TYPE secops_cert_days_remaining gauge
secops_cert_days_remaining{env="dmz"} ${CERT_DAYS}
EOF
