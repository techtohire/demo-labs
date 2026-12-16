#!/usr/bin/env python3
"""
Automate installation of the pinned VyOS rolling nightly ISO onto a clean
4 GiB qcow2 base image for GNS3 using KVM + serial console (pexpect).

After installation, boots the installed qcow2 once to enable SSH on port 22
so every GNS3 overlay node cloned from this base image has SSH ready.
"""

import argparse
import os
import subprocess
import sys
import time
import pexpect

VYOS_TAG = "2026.12.15-0019-rolling"
DEFAULT_ISO = os.path.expanduser(
    f"~/copilot-lab/downloads/vyos-{VYOS_TAG}-generic-amd64.iso"
)
DEFAULT_QCOW2 = os.path.expanduser(
    f"~/GNS3/images/QEMU/vyos-rolling-{VYOS_TAG}.qcow2"
)
LAB_PASSWORD = os.environ.get("VYOS_LAB_PASSWORD", "CHANGE-ME-lab-password")


def run_install(iso_path: str, qcow2_path: str, disk_size: str = "4G") -> None:
    if not os.path.isfile(iso_path):
        raise FileNotFoundError(f"VyOS ISO not found: {iso_path}")

    os.makedirs(os.path.dirname(qcow2_path), exist_ok=True)
    if os.path.exists(qcow2_path):
        print(f"Removing existing {qcow2_path} for clean install...")
        os.remove(qcow2_path)

    print(f"Creating {disk_size} qcow2 disk at {qcow2_path}...")
    subprocess.run(
        ["qemu-img", "create", "-f", "qcow2", qcow2_path, disk_size],
        check=True,
    )

    qemu_cmd = (
        f"qemu-system-x86_64 -enable-kvm -cpu host -m 1536 -smp 2 "
        f"-drive file={qcow2_path},if=virtio,format=qcow2 "
        f"-cdrom {iso_path} -boot d "
        f"-nographic -no-reboot -net none"
    )
    print("Booting VyOS live ISO for serial install...")
    child = pexpect.spawn(qemu_cmd, encoding="utf-8", codec_errors="ignore", timeout=240)
    child.logfile_read = sys.stdout

    try:
        # Wait for GRUB or live login; if GRUB menu appears, press Enter on default entry
        idx = child.expect([r"vyos login:", r"The highlighted entry will be executed"], timeout=180)
        if idx == 1:
            time.sleep(0.5)
            child.send("\r")
            child.expect(r"vyos login:", timeout=180)

        time.sleep(1)
        child.sendline("vyos")
        child.expect(r"Password:", timeout=30)
        child.sendline("vyos")
        child.expect(r"vyos@vyos:~\$", timeout=30)

        print("\n[installer] Logged into VyOS live ISO. Starting `install image`...")
        child.sendline("install image")

        # Drive interactive prompts dynamically across VyOS rolling versions
        deadline = time.time() + 420
        while time.time() < deadline:
            i = child.expect(
                [
                    r"Would you like to continue\?.*",
                    r"What would you like to name this image\?.*",
                    r"Please enter a password for the \"vyos\" user:",
                    r"Please confirm password for the \"vyos\" user:",
                    r"What console should be used by default\?.*",
                    r"Which one should be used for installation\?.*",
                    r"Installation will delete all data on the drive\. Continue\?.*",
                    r"Would you like to use all the free space on the drive\?.*",
                    r"What size root partition would you like\?.*",
                    r"Which (?:one|file) (?:should I copy|would you like).*",
                    r"Are you sure you want to continue\?.*",
                    r"The image installed successfully.*",
                    r"Done!",
                    r"vyos@vyos:~\$",
                    pexpect.EOF,
                ],
                timeout=180,
            )
            time.sleep(0.4)
            if i == 0:  # Would you like to continue?
                child.sendline("y")
            elif i == 1:  # Image name
                child.sendline("")
            elif i in (2, 3):  # Password + confirm
                child.sendline(LAB_PASSWORD)
            elif i == 4:  # Console type: choose S (Serial) for GNS3 telnet console
                child.sendline("S")
            elif i == 5:  # Which one should be used for installation? (Default: /dev/vda)
                child.sendline("")
            elif i == 6:  # Installation will delete all data on the drive. Continue? [y/N]
                child.sendline("y")
            elif i == 7:  # Would you like to use all the free space on the drive? [Y/n]
                child.sendline("Y")
            elif i == 8:  # Root partition size
                child.sendline("")
            elif i == 9:  # Config file to copy
                child.sendline("")
            elif i == 10:  # Are you sure you want to continue?
                child.sendline("y")
            elif i in (11, 12):  # Installed successfully / Done!
                print("\n[installer] `install image` completed!")
                child.expect(r"vyos@vyos:~\$", timeout=30)
                break
            elif i == 13:  # Prompt returned
                break
            elif i == 14:
                break

        print("\n[installer] Powering off live ISO...")
        child.sendline("poweroff")
        idx = child.expect([r"Are you sure you want to poweroff.*", pexpect.EOF], timeout=30)
        if idx == 0:
            child.sendline("y")
            child.expect(pexpect.EOF, timeout=90)
    finally:
        child.close(force=True)

    print("\n[installer] Base disk install complete. Booting installed image to enable SSH...")
    boot_and_enable_ssh(qcow2_path)


def boot_and_enable_ssh(qcow2_path: str) -> None:
    qemu_cmd = (
        f"qemu-system-x86_64 -enable-kvm -cpu host -m 1536 -smp 2 "
        f"-drive file={qcow2_path},if=virtio,format=qcow2 "
        f"-nographic -no-reboot -net none"
    )
    child = pexpect.spawn(qemu_cmd, encoding="utf-8", codec_errors="ignore", timeout=240)
    child.logfile_read = sys.stdout
    try:
        child.expect(r"vyos login:", timeout=180)
        time.sleep(1)
        child.sendline("vyos")
        child.expect(r"Password:", timeout=30)
        child.sendline(LAB_PASSWORD)
        child.expect(r"vyos@vyos:~\$", timeout=30)

        child.sendline("configure")
        child.expect(r"vyos@vyos#", timeout=30)
        child.sendline("set service ssh port 22")
        child.expect(r"vyos@vyos#", timeout=30)
        child.sendline("commit")
        child.expect(r"vyos@vyos#", timeout=60)
        child.sendline("save")
        child.expect(r"vyos@vyos#", timeout=60)
        child.sendline("exit")
        child.expect(r"vyos@vyos:~\$", timeout=30)

        child.sendline("show version")
        child.expect(r"vyos@vyos:~\$", timeout=30)

        child.sendline("poweroff")
        idx = child.expect([r"Are you sure you want to poweroff.*", pexpect.EOF], timeout=30)
        if idx == 0:
            child.sendline("y")
            child.expect(pexpect.EOF, timeout=90)
    finally:
        child.close(force=True)

    print(f"\n[installer] Clean VyOS base image ready at {qcow2_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Install VyOS ISO to qcow2 base image.")
    parser.add_argument("--iso", default=DEFAULT_ISO, help="Path to VyOS rolling ISO")
    parser.add_argument("--qcow2", default=DEFAULT_QCOW2, help="Output qcow2 path")
    parser.add_argument("--size", default="4G", help="Virtual disk size (default: 4G)")
    args = parser.parse_args()
    run_install(args.iso, args.qcow2, args.size)


if __name__ == "__main__":
    main()
