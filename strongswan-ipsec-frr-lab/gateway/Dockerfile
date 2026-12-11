FROM quay.io/frrouting/frr:10.4.0

RUN apk add --no-cache \
        strongswan=5.9.13-r2 \
        iptables=1.8.10-r3 \
        tcpdump=4.99.4-r1 \
    && mkdir -p /var/run/charon /etc/swanctl/conf.d \
    && printf 'service integrated-vtysh-config\n' > /etc/frr/vtysh.conf \
    && chown frr:frr /etc/frr/vtysh.conf

COPY xfrm-updown.sh /usr/local/sbin/xfrm-updown.sh
COPY entrypoint.sh /usr/local/sbin/gateway-entrypoint.sh

RUN chmod +x /usr/local/sbin/xfrm-updown.sh /usr/local/sbin/gateway-entrypoint.sh

ENTRYPOINT ["/usr/local/sbin/gateway-entrypoint.sh"]
