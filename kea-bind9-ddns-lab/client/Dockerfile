FROM alpine:3.21

RUN apk add --no-cache \
    bind-tools \
    iproute2

COPY udhcpc.script /usr/local/libexec/lab-udhcpc.script
COPY lab-dhcp /usr/local/bin/lab-dhcp

RUN chmod 0755 /usr/local/libexec/lab-udhcpc.script /usr/local/bin/lab-dhcp

CMD ["sleep", "infinity"]
