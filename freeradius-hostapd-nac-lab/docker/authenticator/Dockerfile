FROM alpine:3.21

RUN apk add --no-cache \
    hostapd \
    iproute2 \
    dnsmasq \
    nftables \
    python3 \
    tcpdump \
    iputils \
    bash

COPY entrypoint.sh /usr/local/bin/entrypoint.sh
COPY nac-controller.py /usr/local/bin/nac-controller.py

RUN chmod +x /usr/local/bin/entrypoint.sh /usr/local/bin/nac-controller.py \
    && mkdir -p /var/run/hostapd /var/lib/misc /var/log

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
