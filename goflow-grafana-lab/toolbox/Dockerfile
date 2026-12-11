FROM alpine:3.21

RUN apk add --no-cache \
        curl \
        jq \
        iputils \
        bash \
        python3

CMD ["sh", "-c", "trap 'exit 0' TERM INT; while true; do sleep 3600 & wait $!; done"]
