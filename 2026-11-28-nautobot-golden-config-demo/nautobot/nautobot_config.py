"""Nautobot configuration for the Golden Config local lab."""
import os
from nautobot.core.settings import *  # noqa: F401,F403

ALLOWED_HOSTS = ["*"]

PLUGINS = [
    "nautobot_plugin_nornir",
    "nautobot_golden_config",
]

PLUGINS_CONFIG = {
    "nautobot_plugin_nornir": {
        "nornir_settings": {
            "credentials": "nautobot_plugin_nornir.plugins.credentials.nautobot_secrets.CredentialsNautobotSecrets",
            "runner": {
                "plugin": "threaded",
                "options": {
                    "num_workers": 10,
                },
            },
        },
        "use_config_context": {
            "secrets": False,
            "connection_options": True,
        },
    },
    "nautobot_golden_config": {
        "enable_backup": True,
        "enable_intended": True,
        "enable_compliance": True,
        "enable_sotagg": True,
        "enable_plan": True,
        "enable_deploy": True,
        "enable_postprocessing": False,
        "default_deploy_status": "Not Approved",
        "default_framework": {
            "cisco_ios": "netmiko",
            "all": "netmiko",
        },
        "sot_agg_transposer": None,
        "get_custom_compliance": None,
        "per_feature_bar_width": 0.15,
        "per_feature_width": 13,
        "per_feature_height": 4,
    },
}

# Expose dummy lab device credentials via environment variables for Nautobot Secrets
os.environ.setdefault("LAB_DEVICE_USER", "netops")
os.environ.setdefault("LAB_DEVICE_PASS", "LabNetOps2026!")
