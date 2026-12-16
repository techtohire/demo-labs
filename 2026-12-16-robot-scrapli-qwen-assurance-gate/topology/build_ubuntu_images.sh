#!/usr/bin/env bash
set -euo pipefail

# Official Ubuntu 24.04 LTS (Noble) Cloud Image - pinned dated release
UBU_RELEASE="release-20261213"
UBU_IMG_NAME="ubuntu-24.04-server-cloudimg-amd64.img"
UBU_URL="https://cloud-images.ubuntu.com/releases/24.04/${UBU_RELEASE}/${UBU_IMG_NAME}"
UBU_SHA256="ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DOWNLOAD_DIR="${1:-$HOME/rf-lab/downloads}"
QEMU_DIR="$HOME/GNS3/images/QEMU"
BUILD_DIR="$HOME/rf-lab/cloud-init-build"

mkdir -p "$DOWNLOAD_DIR" "$QEMU_DIR" "$BUILD_DIR"
DEST="${DOWNLOAD_DIR}/${UBU_IMG_NAME}"

if [ ! -f "$DEST" ]; then
    echo "Downloading ${UBU_IMG_NAME} (${UBU_RELEASE})..."
    curl -fL --retry 3 -o "$DEST" "$UBU_URL"
else
    echo "Cloud image already present at ${DEST}, verifying checksum..."
fi

echo "${UBU_SHA256}  ${DEST}" | sha256sum -c -

bake_image() {
    local name="$1"
    local out_img="$2"
    local size="$3"
    local seed_dir="$4"
    local ram_mb="${5:-1024}"
    local seed_iso="${BUILD_DIR}/${name}-bake-seed.iso"

    echo "Preparing ${name} base qcow2 (${size}): ${out_img}..."
    cp -f "$DEST" "$out_img"
    qemu-img resize "$out_img" "$size"

    cloud-localds "$seed_iso" \
        "${seed_dir}/user-data" \
        "${seed_dir}/meta-data"

    echo "Booting temporary KVM guest to bake ${name} packages..."
    timeout 480 qemu-system-x86_64 -enable-kvm -cpu host -m "${ram_mb}" -smp 2 \
        -drive file="${out_img}",if=virtio,format=qcow2 \
        -drive file="${seed_iso}",if=virtio,media=cdrom,readonly=on \
        -netdev user,id=n0 -device virtio-net-pci,netdev=n0 \
        -nographic -no-reboot
    echo "Completed bake for ${name}: ${out_img}"
}

# 1. CI / Robot Framework + Scrapli assurance gate node base qcow2 (12G)
bake_image "ci" "${QEMU_DIR}/ubuntu-24.04-ci-20261213.qcow2" "12G" "${SCRIPT_DIR}/cloud-init/ci-bake" 1536

# 2. FRR core router base qcow2 (6G)
bake_image "frr" "${QEMU_DIR}/ubuntu-24.04-frr-20261213.qcow2" "6G" "${SCRIPT_DIR}/cloud-init/frr-bake" 1024

# 3. Branch client host base qcow2 (6G)
bake_image "host" "${QEMU_DIR}/ubuntu-24.04-host-20261213.qcow2" "6G" "${SCRIPT_DIR}/cloud-init/host-bake" 1024

echo "All Ubuntu 24.04 base images ready in ${QEMU_DIR}."
