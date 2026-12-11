FROM ghcr.io/nautobot/nautobot:3.2-py3.12

USER root
RUN pip install --no-cache-dir \
    "nautobot-plugin-nornir==3.4.0" \
    "nautobot-golden-config==3.1.0"
USER nautobot
