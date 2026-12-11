import json, shutil, logging
logging.disable(logging.CRITICAL)
from pyats.topology import loader
from genie.utils.diff import Diff

def learn(feature):
    tb = loader.load("active_tb.yaml")
    d = tb.devices["edge-rtr1"]
    d.connect(log_stdout=False, learn_hostname=True, mit=True, init_exec_commands=[], init_config_commands=[])
    ops = d.learn(feature)
    info = getattr(ops,"info",None) or {k:v for k,v in vars(ops).items() if not k.startswith("_")}
    d.disconnect()
    return info

shutil.copy("mock_pre/edge-rtr1.yaml","active/edge-rtr1.yaml")
before = learn("bgp")
shutil.copy("mock_post/edge-rtr1.yaml","active/edge-rtr1.yaml")
after = learn("bgp")
print("=== BEFORE neighbor keys ===", list((before.get("instance",{}).get("default",{}).get("vrf",{}).get("default",{}).get("neighbor",{})).keys()))
diff = Diff(before, after); diff.findDiff()
print("=== GENIE DIFF ==="); print(str(diff))
json.dump({"before":before,"after":after,"diff":str(diff)}, open("./lab/lab/diff_probe.json","w"), indent=1)
