FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends snmp \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY agent.py /app/agent.py

ENV PYTHONUNBUFFERED=1
EXPOSE 1161/udp

ENTRYPOINT ["python3", "/app/agent.py"]
