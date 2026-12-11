FROM quay.io/frrouting/frr:10.4.0

RUN apk add --no-cache \
    net-snmp \
    iproute2

COPY daemons /etc/frr/daemons
COPY frr.conf /etc/frr/frr.conf
COPY snmpd.conf /etc/snmp/snmpd.conf
COPY entrypoint.sh /usr/local/bin/entrypoint.sh

RUN printf 'service integrated-vtysh-config\n' > /etc/frr/vtysh.conf \
    && chown -R frr:frr /etc/frr \
    && chmod 640 /etc/frr/daemons /etc/frr/frr.conf /etc/frr/vtysh.conf \
    && chmod 755 /usr/local/bin/entrypoint.sh

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
