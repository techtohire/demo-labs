FROM alpine:3.21

RUN apk add --no-cache \
        iputils-ping=20240905-r0 \
        curl=8.14.1-r3 \
        netcat-openbsd=1.226.1.1-r0 \
        iproute2=6.11.0-r0 \
        busybox-extras=1.37.0-r14

COPY entrypoint.sh /usr/local/sbin/host-entrypoint.sh
RUN chmod +x /usr/local/sbin/host-entrypoint.sh

ENTRYPOINT ["/usr/local/sbin/host-entrypoint.sh"]
