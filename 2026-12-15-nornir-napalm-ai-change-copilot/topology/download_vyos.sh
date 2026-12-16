#!/usr/bin/env bash
set -euo pipefail

# Pinned official VyOS rolling nightly build
VYOS_TAG="2026.12.15-0019-rolling"
VYOS_ISO_NAME="vyos-${VYOS_TAG}-generic-amd64.iso"
VYOS_URL="https://github.com/vyos/vyos-nightly-build/releases/download/${VYOS_TAG}/${VYOS_ISO_NAME}"
VYOS_SHA256="a3f29f4559ec2a443f370cacefa5d0037534b2af144013a1b0c63ac6c5d76750"

DOWNLOAD_DIR="${1:-$HOME/copilot-lab/downloads}"
mkdir -p "$DOWNLOAD_DIR"
DEST="${DOWNLOAD_DIR}/${VYOS_ISO_NAME}"

if [ ! -f "$DEST" ]; then
    echo "Downloading ${VYOS_ISO_NAME} from ${VYOS_URL}..."
    curl -fL --retry 3 -o "$DEST" "$VYOS_URL"
else
    echo "ISO already present at ${DEST}, verifying checksum..."
fi

echo "${VYOS_SHA256}  ${DEST}" | sha256sum -c -
echo "Verified ${DEST} (tag ${VYOS_TAG})."
