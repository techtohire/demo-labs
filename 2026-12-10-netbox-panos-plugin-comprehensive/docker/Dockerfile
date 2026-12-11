FROM docker.io/netboxcommunity/netbox:v4.7.7

RUN /usr/local/bin/uv pip install --no-cache \
    "netbox-panorama-configpump-plugin==1.3.1" \
    "netbox-security>=1.6.0"

COPY patch_standalone_panos.py /tmp/patch_standalone_panos.py
RUN /opt/netbox/venv/bin/python /tmp/patch_standalone_panos.py && rm -f /tmp/patch_standalone_panos.py

COPY configuration/plugins.py /etc/netbox/config/plugins.py
COPY scripts/sync_panos_security.py /opt/netbox/netbox/scripts/sync_panos_security.py

RUN SECRET_KEY="build-time-dummy-key-for-collectstatic-only-0123456789abcdef0123" \
    /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py collectstatic --no-input
