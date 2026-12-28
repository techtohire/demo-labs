FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 iputils-ping snmp snmpd lldpd && rm -rf /var/lib/apt/lists/*
COPY start.sh ask.sh neighbor.sh snmp.in /
CMD ["sh","/start.sh"]
