FROM alpine:3.21

RUN apk add --no-cache python3 \
    && addgroup -S exporter \
    && adduser -S -G exporter exporter

WORKDIR /app
COPY flow_exporter.py /app/flow_exporter.py

ENV FLOWS_FILE=/var/lib/goflow/flows.jsonl \
    LISTEN_HOST=0.0.0.0 \
    LISTEN_PORT=9105 \
    POLL_INTERVAL=0.5 \
    PYTHONUNBUFFERED=1

USER exporter

EXPOSE 9105

ENTRYPOINT ["python3", "/app/flow_exporter.py"]
