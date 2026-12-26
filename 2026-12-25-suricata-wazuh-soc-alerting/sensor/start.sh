#!/bin/sh
set -eu
mkdir -p /var/log/suricata
touch /var/log/suricata/eve.json /var/log/suricata/blocked_ips.txt
/var/ossec/bin/wazuh-control start
exec tail -F /var/ossec/logs/ossec.log
