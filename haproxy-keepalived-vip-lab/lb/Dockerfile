FROM haproxy:3.0-alpine

USER root

RUN apk add --no-cache \
    keepalived \
    iproute2 \
    socat \
    procps

COPY entrypoint.sh /usr/local/bin/entrypoint.sh
COPY check-haproxy.sh /usr/local/bin/check-haproxy.sh

RUN chmod 0755 /usr/local/bin/entrypoint.sh /usr/local/bin/check-haproxy.sh

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
