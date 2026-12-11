import os

PLUGINS = [
    "netbox_security",
    "netbox_panorama_configpump_plugin",
]

PLUGINS_CONFIG = {
    "netbox_security": {
        "top_level_menu": True,
    },
    "netbox_panorama_configpump_plugin": {
        "default_request_timeout": 90,
        "default_filename_prefix": "netbox",
        "ignore_ssl_warnings": True,
        "commit_poll_attempts": 45,
        "commit_poll_interval": 3,
        "top_level_menu": True,
        "tokens": {
            "FW_EDGE_01_TOKEN": os.environ.get("PANOS_API_KEY", ""),
        },
    },
}
