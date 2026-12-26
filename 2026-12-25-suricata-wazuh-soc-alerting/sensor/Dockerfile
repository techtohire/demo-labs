FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    suricata jq python3 iptables curl ca-certificates procps lsb-release && \
    curl -fsSL --retry 3 https://packages.wazuh.com/4.x/apt/pool/main/w/wazuh-agent/wazuh-agent_4.9.2-1_amd64.deb -o /tmp/agent.deb && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y /tmp/agent.deb && \
    rm /tmp/agent.deb && rm -rf /var/lib/apt/lists/*
COPY --chown=root:wazuh --chmod=640 ossec.conf /var/ossec/etc/ossec.conf
COPY --chown=root:wazuh --chmod=750 suricata-block-ip /var/ossec/active-response/bin/
COPY --chmod=755 start.sh /start.sh
ENTRYPOINT ["/start.sh"]
