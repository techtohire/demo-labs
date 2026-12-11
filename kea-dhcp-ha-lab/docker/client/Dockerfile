FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        iproute2 \
        iputils-ping \
        isc-dhcp-client \
        jq \
        procps \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/lib/dhcp /run

CMD ["sleep", "infinity"]
