import sys
from pyats.topology import loader
tb = loader.load("probe_tb.yaml")
d = tb.devices["edge-rtr1"]
d.connect(log_stdout=False, learn_hostname=True, mit=True, init_exec_commands=[], init_config_commands=[])
import logging; logging.disable(logging.CRITICAL)
for cmd in sys.argv[1:]:
    try:
        p = d.parse(cmd)
        import json; print("OK:", cmd); print(json.dumps(p, indent=1)[:1500])
    except Exception as e:
        print("PARSEFAIL:", cmd, "->", repr(e)[:300])
d.disconnect()
