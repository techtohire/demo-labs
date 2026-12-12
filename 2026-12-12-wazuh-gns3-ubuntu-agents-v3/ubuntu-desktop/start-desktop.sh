#!/usr/bin/env bash
set -e

# Ensure fresh log files owned by syslog:adm so rsyslogd writes auth.log & syslog cleanly
touch /var/log/auth.log /var/log/syslog
chown syslog:adm /var/log/auth.log /var/log/syslog
chmod 644 /var/log/auth.log /var/log/syslog

# Start rsyslogd and OpenSSH daemon natively (no systemd required inside GNS3 Docker)
rm -f /run/rsyslogd.pid
/usr/sbin/rsyslogd >/dev/null 2>&1 </dev/null
/usr/sbin/sshd

# Launch TigerVNC (:1 on TCP 5901), light-theme XFCE Desktop, and noVNC web console (TCP 6080)
rm -rf /tmp/.X1-lock /tmp/.X11-unix/X1
export USER=root HOME=/root DISPLAY=:1
Xtigervnc :1 -geometry 1280x720 -depth 24 -rfbport 5901 -SecurityTypes None >/tmp/xvnc.log 2>&1 &
sleep 2
nohup websockify --web=/usr/share/novnc/ 6080 localhost:5901 >/tmp/novnc.log 2>&1 </dev/null &
startxfce4 >/tmp/xfce.log 2>&1 &
(
  sleep 4
  xsetroot -solid "#e0f2fe" 2>/dev/null || true
  xfconf-query -c xfce4-desktop -p /backdrop/screen0/monitorVNC-0/workspace0/color-style -n -t int -s 0 2>/dev/null || true
  xfconf-query -c xfce4-desktop -p /backdrop/screen0/monitorVNC-0/workspace0/image-style -n -t int -s 0 2>/dev/null || true
  xfce4-terminal --title="$(hostname) — Ubuntu 24.04 Desktop Agent" --geometry=92x20+90+90 \
    -e "bash -lc 'echo \"=== \$(hostname) (Ubuntu 24.04 Desktop in GNS3) ===\"; ip -4 addr show eth0 | grep inet; echo; echo \"Ready for Wazuh 4.14 Agent monitoring...\"; exec bash'" >/dev/null 2>&1 &
) >/dev/null 2>&1 &

# Keep container alive for GNS3
exec tail -f /var/log/auth.log /var/log/syslog
