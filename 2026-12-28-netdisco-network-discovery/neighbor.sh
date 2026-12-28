set -eu
lldpcli show neighbors -f keyvalue | grep -E 'name=|mgmt-ip=|port.descr='
