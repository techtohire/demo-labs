#!/usr/bin/env bash
set -euo pipefail

# Official Ubuntu 24.04 LTS (Noble) Cloud Image - pinned dated release
UBU_RELEASE="release-20261213"
UBU_IMG_NAME="ubuntu-24.04-server-cloudimg-amd64.img"
UBU_URL="https://cloud-images.ubuntu.com/releases/24.04/${UBU_RELEASE}/${UBU_IMG_NAME}"
UBU_SHA256="ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DOWNLOAD_DIR="${1:-$HOME/copilot-lab/downloads}"
QEMU_DIR="$HOME/GNS3/images/QEMU"
BUILD_DIR="$HOME/copilot-lab/cloud-init-build"

mkdir -p "$DOWNLOAD_DIR" "$QEMU_DIR" "$BUILD_DIR"
DEST="${DOWNLOAD_DIR}/${UBU_IMG_NAME}"

if [ ! -f "$DEST" ]; then
    echo "Downloading ${UBU_IMG_NAME} (${UBU_RELEASE})..."
    curl -fL --retry 3 -o "$DEST" "$UBU_URL"
fi

echo "${UBU_SHA256}  ${DEST}" | sha256sum -c -

echo "Preparing ctrl base qcow2 (10G)..."
cp -f "$DEST" "${QEMU_DIR}/ubuntu-24.04-ctrl-20261213.qcow2"
qemu-img resize "${QEMU_DIR}/ubuntu-24.04-ctrl-20261213.qcow2" 10G

echo "Preparing FRR base qcow2 (6G) and installing official apt frr package..."
cp -f "$DEST" "${QEMU_DIR}/ubuntu-24.04-frr-20261213.qcow2"
qemu-img resize "${QEMU_DIR}/ubuntu-24.04-frr-20261213.qcow2" 6G

cloud-localds "${BUILD_DIR}/frr-bake-seed.iso" \
    "${SCRIPT_DIR}/cloud-init/frr-base/user-data" \
    "${SCRIPT_DIR}/cloud-init/frr-base/meta-data"

timeout 360 qemu-system-x86_64 -enable-kvm -cpu host -m 1024 -smp 2 \
    -drive file="${QEMU_DIR}/ubuntu-24.04-frr-20261213.qcow2",if=virtio,format=qcow2 \
    -drive file="${BUILD_DIR}/frr-bake-seed.iso",if=virtio,media=cdrom,readonly=on \
    -netdev user,id=n0 -device virtio-net-pci,netdev=n0 \
    -nographic -no-reboot

echo "Ready: ${QEMU_DIR}/ubuntu-24.04-ctrl-20261213.qcow2 and ubuntu-24.04-frr-20261213.qcow2"
