FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        isc-dhcp-client \
        iproute2 \
        iputils-ping \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/lib/dhcp /var/log /run

COPY dhclient6-script.sh /usr/local/sbin/dhclient6-script.sh
COPY entrypoint.sh /usr/local/sbin/entrypoint.sh
COPY renew-dhcp6.sh /usr/local/sbin/renew-dhcp6.sh

RUN chmod +x /usr/local/sbin/dhclient6-script.sh \
             /usr/local/sbin/entrypoint.sh \
             /usr/local/sbin/renew-dhcp6.sh

ENTRYPOINT ["/usr/local/sbin/entrypoint.sh"]
