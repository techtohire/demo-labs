set -eu
ip tuntap add dev trunk mode tap
ip link set trunk up
qemu-system-x86_64 -accel kvm -cpu host -m 512 -display none -daemonize -serial unix:/tmp/console,server=on,wait=off -drive file=chr-7.20.6.img,format=raw,if=virtio -netdev user,id=control,hostfwd=tcp::1222-:22,hostfwd=tcp::1280-:80 -device virtio-net-pci,netdev=control -netdev tap,id=data,ifname=trunk,script=no,downscript=no -device virtio-net-pci,netdev=data

ip -brief link show trunk
