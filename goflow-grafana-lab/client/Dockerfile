FROM alpine:3.21

RUN apk add --no-cache \
        iproute2 \
        iputils \
        python3 \
        netcat-openbsd \
        curl

COPY tcp_sink.py /usr/local/bin/tcp_sink.py
COPY entrypoint.sh /usr/local/bin/client-entrypoint.sh
RUN chmod +x /usr/local/bin/tcp_sink.py /usr/local/bin/client-entrypoint.sh

ENTRYPOINT ["/usr/local/bin/client-entrypoint.sh"]
