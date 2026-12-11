import logging, sys
logging.basicConfig(level=logging.INFO)
from pyats.topology import loader
tb = loader.load("probe_tb.yaml")
d = tb.devices["edge-rtr1"]
d.connect(log_stdout=True, learn_hostname=True, mit=True, init_exec_commands=[], init_config_commands=[])
feat = sys.argv[1]
try:
    ops = d.learn(feat)
    print("LEARN_OK", feat, type(ops))
except Exception as e:
    print("LEARN_ERR", feat, e)
d.disconnect()
