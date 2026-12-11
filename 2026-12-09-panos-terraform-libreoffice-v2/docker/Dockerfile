FROM alpine:3.20
RUN apk add --no-cache curl netcat-openbsd busybox-extras bind-tools python3 openssl iproute2 iputils bash
COPY lab_web.py /usr/local/bin/lab_web.py
RUN chmod +x /usr/local/bin/lab_web.py
CMD ["/bin/sh", "-c", "while true; do sleep 3600; done"]
