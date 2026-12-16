#!/usr/bin/env bash
set -euo pipefail

# Manage live Zeek capture on the OVS SPAN/mirror interface (eth2).
# Subcommands:
#   install-service          Install/update zeek-mirror.service systemd unit
#   start                    Prepare eth2 and start zeek-mirror.service
#   stop                     Stop zeek-mirror.service
#   restart                  Restart zeek-mirror.service
#   status                   Show service status, eth2 flags, and live log line counts
#   snapshot [dest_dir]      Copy complete lines from live logs into a clean snapshot dir
#   rotate [label]           Archive current live logs and start fresh live capture
#   slice <since_ts> <dir>   Extract rows with ts >= since_ts from live logs into <dir>
#                            without interrupting live capture (ideal for triage verify)

MIRROR_IFACE="${MIRROR_IFACE:-eth2}"
ZEEK_BIN="${ZEEK_BIN:-/opt/zeek/bin/zeek}"
ZEEK_POLICY="${ZEEK_POLICY:-/etc/zeek-lab/local.zeek}"
ZEEK_LOG_ROOT="/var/log/zeek-lab"
ZEEK_LIVE_DIR="${ZEEK_LOG_ROOT}/live"
ZEEK_SNAP_ROOT="${ZEEK_LOG_ROOT}/snapshots"
ZEEK_ARCH_ROOT="${ZEEK_LOG_ROOT}/archive"
SERVICE_NAME="zeek-mirror.service"

prep_iface() {
    sudo ip addr flush dev "${MIRROR_IFACE}" 2>/dev/null || true
    sudo ip link set dev "${MIRROR_IFACE}" up promisc on
    sudo ethtool -K "${MIRROR_IFACE}" gro off gso off tso off lro off rx off tx off 2>/dev/null || true
}

install_service() {
    sudo mkdir -p "${ZEEK_LIVE_DIR}" "${ZEEK_SNAP_ROOT}" "${ZEEK_ARCH_ROOT}"
    sudo tee "/etc/systemd/system/${SERVICE_NAME}" >/dev/null <<EOF
[Unit]
Description=Zeek Live SPAN Sensor on ${MIRROR_IFACE}
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=${ZEEK_LIVE_DIR}
ExecStartPre=/usr/sbin/ip link set dev ${MIRROR_IFACE} up promisc on
ExecStartPre=-/usr/sbin/ethtool -K ${MIRROR_IFACE} gro off gso off tso off lro off rx off tx off
ExecStart=${ZEEK_BIN} -C -i ${MIRROR_IFACE} ${ZEEK_POLICY}
Restart=always
RestartSec=2
KillSignal=SIGTERM
TimeoutStopSec=10

[Install]
WantedBy=multi-user.target
EOF
    sudo systemctl daemon-reload
    sudo systemctl enable "${SERVICE_NAME}" >/dev/null
    echo "[run_zeek] Installed and enabled ${SERVICE_NAME}"
}

cmd_start() {
    if [[ ! -f "/etc/systemd/system/${SERVICE_NAME}" ]]; then
        install_service
    fi
    prep_iface
    sudo systemctl start "${SERVICE_NAME}"
    sleep 2
    sudo systemctl is-active --quiet "${SERVICE_NAME}"
    echo "[run_zeek] ${SERVICE_NAME} is active on ${MIRROR_IFACE} -> ${ZEEK_LIVE_DIR}"
}

cmd_stop() {
    sudo systemctl stop "${SERVICE_NAME}" || true
    echo "[run_zeek] ${SERVICE_NAME} stopped"
}

cmd_restart() {
    prep_iface
    sudo systemctl restart "${SERVICE_NAME}"
    sleep 2
    sudo systemctl is-active --quiet "${SERVICE_NAME}"
    echo "[run_zeek] ${SERVICE_NAME} restarted"
}

cmd_status() {
    echo "=== systemd ==="
    sudo systemctl status "${SERVICE_NAME}" --no-pager -l | head -n 20 || true
    echo "=== interface ${MIRROR_IFACE} ==="
    ip -s link show dev "${MIRROR_IFACE}" || true
    echo "=== live logs (${ZEEK_LIVE_DIR}) ==="
    for f in conn.log http.log dns.log ssl.log; do
        if [[ -f "${ZEEK_LIVE_DIR}/${f}" ]]; then
            lines=$(grep -vc '^#' "${ZEEK_LIVE_DIR}/${f}" || true)
            size=$(stat -c '%s' "${ZEEK_LIVE_DIR}/${f}")
            printf "  %-10s records=%-6s bytes=%s\n" "${f}" "${lines}" "${size}"
        else
            printf "  %-10s (not created yet)\n" "${f}"
        fi
    done
}

# Copy complete newline-terminated lines from Zeek TSV logs so RITA never reads
# a half-written record while Zeek continues capturing live.
cmd_snapshot() {
    local ts dest
    ts="$(date -u +%Y%m%dT%H%M%SZ)"
    dest="${1:-${ZEEK_SNAP_ROOT}/${ts}}"
    sudo mkdir -p "${dest}"

    local copied=0
    for f in conn.log http.log dns.log ssl.log files.log weird.log; do
        if [[ -s "${ZEEK_LIVE_DIR}/${f}" ]]; then
            # Copy only complete lines ending in newline; append #close marker cleanly if missing
            sudo python3 - "${ZEEK_LIVE_DIR}/${f}" "${dest}/${f}" <<'PY'
import sys
src, dst = sys.argv[1], sys.argv[2]
with open(src, "rb") as fin:
    data = fin.read()
last_nl = data.rfind(b"\n")
if last_nl != -1:
    data = data[: last_nl + 1]
with open(dst, "wb") as fout:
    fout.write(data)
PY
            sudo chmod 0644 "${dest}/${f}"
            copied=$((copied + 1))
        fi
    done

    if [[ "${copied}" -eq 0 ]]; then
        echo "[run_zeek] ERROR: No non-empty Zeek logs found in ${ZEEK_LIVE_DIR}" >&2
        exit 1
    fi

    sudo ln -sfn "${dest}" "${ZEEK_SNAP_ROOT}/latest"
    echo "${dest}"
}

cmd_rotate() {
    local label arch_dir
    label="${1:-$(date -u +%Y%m%dT%H%M%SZ)}"
    arch_dir="${ZEEK_ARCH_ROOT}/${label}"
    sudo systemctl stop "${SERVICE_NAME}" || true
    sudo mkdir -p "${arch_dir}"
    if ls "${ZEEK_LIVE_DIR}"/*.log >/dev/null 2>&1; then
        sudo mv "${ZEEK_LIVE_DIR}"/*.log "${arch_dir}/"
    fi
    sudo rm -f "${ZEEK_LIVE_DIR}"/.state* 2>/dev/null || true
    prep_iface
    sudo systemctl start "${SERVICE_NAME}"
    sleep 2
    sudo systemctl is-active --quiet "${SERVICE_NAME}"
    echo "[run_zeek] Archived previous logs to ${arch_dir}; fresh live capture active in ${ZEEK_LIVE_DIR}"
}

cmd_slice() {
    local since_ts="${1:-}"
    local out_dir="${2:-}"
    if [[ -z "${since_ts}" || -z "${out_dir}" ]]; then
        echo "Usage: $0 slice <since_epoch_float> <out_dir>" >&2
        exit 2
    fi
    sudo mkdir -p "${out_dir}"
    sudo python3 - "${ZEEK_LIVE_DIR}" "${out_dir}" "${since_ts}" <<'PY'
import os, sys

live_dir, out_dir, since_s = sys.argv[1], sys.argv[2], sys.argv[3]
since_ts = float(since_s)

for fname in ("conn.log", "http.log", "dns.log", "ssl.log"):
    src = os.path.join(live_dir, fname)
    dst = os.path.join(out_dir, fname)
    if not os.path.isfile(src):
        continue
    headers = []
    rows = []
    sep = "\t"
    with open(src, "r", encoding="utf-8", errors="replace") as fin:
        for line in fin:
            if not line.endswith("\n"):
                continue
            if line.startswith("#"):
                if line.startswith("#close"):
                    continue
                if line.startswith("#separator"):
                    parts = line.strip().split(" ", 1)
                    if len(parts) == 2 and parts[1] == r"\x09":
                        sep = "\t"
                headers.append(line)
            else:
                first_field = line.split(sep, 1)[0]
                try:
                    ts = float(first_field)
                except ValueError:
                    continue
                if ts >= since_ts:
                    rows.append(line)
    with open(dst, "w", encoding="utf-8") as fout:
        fout.writelines(headers)
        fout.writelines(rows)
    os.chmod(dst, 0o644)
PY
    echo "${out_dir}"
}

case "${1:-}" in
    install-service) install_service ;;
    start)           cmd_start ;;
    stop)            cmd_stop ;;
    restart)         cmd_restart ;;
    status)          cmd_status ;;
    snapshot)        cmd_snapshot "${2:-}" ;;
    rotate)          cmd_rotate "${2:-}" ;;
    slice)           cmd_slice "${2:-}" "${3:-}" ;;
    *)
        echo "Usage: $0 {install-service|start|stop|restart|status|snapshot [dir]|rotate [label]|slice <since_ts> <out_dir>}" >&2
        exit 2
        ;;
esac
