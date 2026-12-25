FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    suricata \
    jq \
    python3 \
    python3-scapy \
    tcpdump \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /lab
COPY config/suricata.yaml /lab/config/suricata.yaml
COPY config/threshold.config /lab/config/threshold.config
COPY rules/custom.rules /lab/rules/custom.rules
COPY scripts/generate_attack_pcap.py /lab/scripts/generate_attack_pcap.py
COPY scripts/jq_triage.sh /lab/scripts/jq_triage.sh
COPY scripts/run_demo.sh /lab/scripts/run_demo.sh
RUN chmod +x /lab/scripts/jq_triage.sh /lab/scripts/run_demo.sh \
    && mkdir -p /lab/pcaps /lab/logs /lab/logs_tuned /lab/out
CMD ["/lab/scripts/run_demo.sh"]
