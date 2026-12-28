"""Compare the saved model proposal with Network Sketcher's own export."""
from ast import literal_eval
import json
from campus import folder,validate

def check():
    p=json.loads((folder/"plan.json").read_text(encoding="utf8"))
    validate(p)
    lines=(folder/"[AI_Context]Campus.txt").read_text(encoding="utf8").splitlines()
    def read(section):
        i=lines.index("** show_"+section)+1
        return literal_eval(lines[i])
    def cable(a,b):
        return tuple(sorted((tuple(a),tuple(b))))
    expected=set()
    addresses=set()
    groups=set()
    for side in ("left","right"):
        router=(p[side],"GigabitEthernet "+p[side+"_port"])
        switch=(p["switch"],"GigabitEthernet "+p["switch_"+side])
        expected.add(cable(router,switch))
        groups.add((*switch,"Vlan"+p["group"]))
        addresses.add((*router,p[side+"_address"]))
    actual={cable(*row) for row in read("l1_link")}
    if actual != expected:
        raise ValueError("Cable ends differ.")
    for a,b in sorted(actual):
        print("Cable matches",*a,"to",*b)
    if groups != {(d,i,g) for d,i,_,g,_ in read("l2_interface") if g}:
        raise ValueError("Switch groups differ.")
    print("Both switch ports match group",p["group"])
    if addresses != {(d,i,a) for d,i,_,a in read("l3_interface") if a}:
        raise ValueError("Router addresses differ.")
    print("Both router addresses match.")
    return actual
if __name__=="__main__":
    check()
