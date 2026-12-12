FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    xfce4 xfce4-terminal dbus-x11 x11-utils xauth \
    adwaita-icon-theme fonts-dejavu-core mousepad thunar \
    tigervnc-standalone-server novnc websockify \
    openssh-server rsyslog sudo curl gnupg ca-certificates lsb-release \
    iproute2 iputils-ping net-tools procps nano python3 sshpass \
    && rm -rf /var/lib/apt/lists/*

# Create standard non-privileged desktop user (not in sudoers — triggers Wazuh sudo alerts if abused)
RUN useradd -m -s /bin/bash analyst && echo "analyst:LabUser2026!" | chpasswd \
    && echo "root:LabRoot2026!" | chpasswd \
    && mkdir -p /var/run/sshd /opt/finance-app \
    && sed -i 's/^#\?PermitRootLogin.*/PermitRootLogin yes/' /etc/ssh/sshd_config \
    && sed -i 's/^#\?PasswordAuthentication.*/PasswordAuthentication yes/' /etc/ssh/sshd_config \
    && sed -i 's/^module(load="imklog")/#module(load="imklog")/' /etc/rsyslog.conf

# Seed a synthetic monitored lab directory for Real-Time Wazuh FIM demos
RUN printf "DB_HOST=192.0.2.50\nAPP_ENV=isolated-gns3-lab\nSECRET_MARKER=LAB_BASELINE_ONLY\n" > /opt/finance-app/config.env

# Configure clean light-theme XFCE desktop & light-theme terminal for analyst and root
RUN mkdir -p /root/.config/xfce4/xfconf/xfce-perchannel-xml /root/.config/xfce4/terminal /root/.vnc \
    && cat > /root/.config/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<channel name="xsettings" version="1.0">
  <property name="Net" type="empty">
    <property name="ThemeName" type="string" value="Adwaita"/>
    <property name="IconThemeName" type="string" value="Adwaita"/>
  </property>
</channel>
EOF
RUN cat > /root/.config/xfce4/terminal/terminalrc <<'EOF'
[Configuration]
ColorForeground=#0f172a
ColorBackground=#ffffff
ColorCursor=#2563eb
FontName=DejaVu Sans Mono 11
MiscMenubarDefault=TRUE
MiscDefaultGeometry=96x26
EOF
RUN cat > /root/.vnc/xstartup <<'EOF'
#!/bin/sh
unset SESSION_MANAGER
unset DBUS_SESSION_BUS_ADDRESS
xsetroot -solid "#dbeafe"
(sleep 3 && xfce4-terminal --title="$(hostname) — Ubuntu 24.04 Desktop Agent" --geometry=96x24+60+60 &) >/dev/null 2>&1
exec startxfce4
EOF
RUN chmod +x /root/.vnc/xstartup

COPY start-desktop.sh /usr/local/bin/start-desktop.sh
RUN chmod +x /usr/local/bin/start-desktop.sh

EXPOSE 22 5901 6080
CMD ["/usr/local/bin/start-desktop.sh"]
