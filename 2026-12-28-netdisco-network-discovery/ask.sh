set -eu
key=$READ_KEY
if [ "${1:-}" = wrong ]; then key=$(openssl rand -hex 8 2>/dev/null || date +%s); fi
exec snmpget -v2c -c "$key" -t 2 -r 0 -On 10.136.0.12 .1.3.6.1.2.1.1.5.0
