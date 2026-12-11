FROM quay.io/frrouting/frr:10.4.0

RUN apk add --no-cache \
        softflowd \
        iputils \
        procps \
        iproute2 \
    && mkdir -p /etc/softflowd /var/run

COPY daemons /etc/frr/daemons
COPY entrypoint.sh /usr/local/bin/router-entrypoint.sh
RUN chmod +x /usr/local/bin/router-entrypoint.sh \
    && chown frr:frr /etc/frr/daemons

ENTRYPOINT ["/sbin/tini", "--", "/usr/local/bin/router-entrypoint.sh"]
