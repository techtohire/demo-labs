# =============================================================================
# FreeRADIUS EAP-TLS Lab — Supplicant Container (eapol_test)
# =============================================================================
# Thin image based on pinned Ubuntu 24.04 installing the official `eapoltest`
# package (from upstream wpa_supplicant) to drive real EAP-TLS over RADIUS
# exchanges against FreeRADIUS without a physical 802.1X switch.
# =============================================================================
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        eapoltest \
        openssl \
    && rm -rf /var/lib/apt/lists/*

COPY eapol_test/ /etc/eapol_test/
RUN chmod 0644 /etc/eapol_test/*.conf

USER ubuntu

CMD ["sleep", "infinity"]
