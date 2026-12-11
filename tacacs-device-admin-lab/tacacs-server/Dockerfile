FROM debian:bookworm-slim AS builder

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ca-certificates \
    git \
    libcrypt-dev \
    libpcre2-dev \
    libssl-dev \
    make \
    perl \
    pkg-config \
    zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /usr/src
RUN git clone --depth 1 https://github.com/MarcJHuber/event-driven-servers.git

WORKDIR /usr/src/event-driven-servers
RUN ./configure --prefix=/usr/local tac_plus-ng \
    && make \
    && make install

FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    iproute2 \
    libcrypt1 \
    libpcre2-8-0 \
    libssl3 \
    zlib1g \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local /usr/local
RUN ldconfig \
    && mkdir -p /etc/tac_plus-ng /var/log/tac_plus-ng

COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod 0755 /usr/local/bin/entrypoint.sh

EXPOSE 49/tcp

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
