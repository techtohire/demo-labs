#!/usr/bin/env bash
# Reproducible Ephemeral OPNsense + ZedmOS NGFW Lab Launcher (QEMU/KVM)
# Requires: qemu-system-x86_64, qemu-img, /dev/kvm, and an OPNsense serial/VGA image.
# Sizing: 4 vCPUs (-cpu host for AES-NI/AVX2 required by ZedmOS) + 8 GiB RAM.
set -euo pipefail

OPNSENSE_BASE_IMG="${OPNSENSE_BASE_IMG:-/path/to/OPNsense-26.1.6-serial-amd64.img}"
LAB_WORK_DIR="${LAB_WORK_DIR:-$(mktemp -d /tmp/opnsense-zedmos-lab.XXXXXX)}"
OVERLAY_IMG="${LAB_WORK_DIR}/opnsense-overlay.qcow2"
GUI_FWD_PORT="${GUI_FWD_PORT:-18443}"
SSH_FWD_PORT="${SSH_FWD_PORT:-12222}"
LAN_MCAST_PORT="${LAN_MCAST_PORT:-12345}"

cleanup() {
  echo "[cleanup] Stopping ephemeral OPNsense VM and removing ${LAB_WORK_DIR}..."
  if [[ -n "${VM_PID:-}" ]] && kill -0 "${VM_PID}" 2>/dev/null; then
    kill "${VM_PID}" || true
    wait "${VM_PID}" 2>/dev/null || true
  fi
  rm -rf "${LAB_WORK_DIR}"
}
trap cleanup EXIT INT TERM

if [[ ! -f "${OPNSENSE_BASE_IMG}" ]]; then
  echo "ERROR: Set OPNSENSE_BASE_IMG to your local OPNsense .img/.qcow2 file." >&2
  exit 1
fi

echo "[1/3] Creating ephemeral copy-on-write overlay (${OVERLAY_IMG})..."
qemu-img create -f qcow2 -F raw -b "${OPNSENSE_BASE_IMG}" "${OVERLAY_IMG}" 24G >/dev/null

echo "[2/3] Launching OPNsense + ZedmOS NGFW VM (4 vCPU host, 8 GiB RAM, VirtIO NICs)..."
echo "      Web GUI forwarded: https://127.0.0.1:${GUI_FWD_PORT}"
echo "      SSH forwarded:     ssh -p ${SSH_FWD_PORT} root@127.0.0.1"
echo "[3/3] Press Ctrl-A then X to exit serial console (VM + overlay auto-delete on exit)."

qemu-system-x86_64 \
  -enable-kvm \
  -cpu host \
  -smp 4 \
  -m 8192 \
  -drive "file=${OVERLAY_IMG},format=qcow2,if=virtio" \
  -netdev "user,id=wan0,hostfwd=tcp:127.0.0.1:${GUI_FWD_PORT}-:443,hostfwd=tcp:127.0.0.1:${SSH_FWD_PORT}-:22" \
  -device virtio-net-pci,netdev=wan0,mac=52:54:00:12:34:01 \
  -netdev "socket,id=lan0,mcast=230.0.0.1:${LAN_MCAST_PORT}" \
  -device virtio-net-pci,netdev=lan0,mac=52:54:00:12:34:02 \
  -nographic
