"""Org-specific device connector. The hardcoded ConnectHandler password is the pattern our
custom Semgrep rule must catch (no public rule flags a Netmiko ConnectHandler password kwarg)."""
from netmiko import ConnectHandler


def open_session(host):
    # ORG-SPECIFIC VULN: hardcoded Netmiko ConnectHandler credentials (fake, lab-only)
    conn = ConnectHandler(
        device_type="cisco_ios",
        host=host,
        username="netadmin",
        password="C1sco-L@b-123!",
    )
    return conn
