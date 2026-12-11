FROM quay.io/frrouting/frr:10.3.1

RUN apk add --no-cache openssh-server sudo bash \
    && ssh-keygen -A \
    && adduser -D -s /usr/local/bin/vtysh-shell netops \
    && echo "netops:LabNetOps2026!" | chpasswd \
    && addgroup netops frrvty \
    && echo "netops ALL=(ALL) NOPASSWD: /usr/bin/vtysh" > /etc/sudoers.d/netops \
    && sed -i 's/#PasswordAuthentication yes/PasswordAuthentication yes/' /etc/ssh/sshd_config \
    && sed -i 's/PasswordAuthentication no/PasswordAuthentication yes/' /etc/ssh/sshd_config \
    && sed -i 's/#PermitRootLogin.*/PermitRootLogin no/' /etc/ssh/sshd_config

COPY vtysh-shell /usr/local/bin/vtysh-shell
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /usr/local/bin/vtysh-shell /entrypoint.sh

EXPOSE 22
ENTRYPOINT ["/entrypoint.sh"]
