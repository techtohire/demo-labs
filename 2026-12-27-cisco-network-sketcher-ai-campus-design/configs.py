"""Write one review file per device. No commands are sent."""
import ipaddress,json
from campus import folder,validate
from check import check
check()
plan=json.loads((folder/"plan.json").read_text(encoding="utf8"))
validate(plan)
for side,peer in [("left","right"),("right","left")]:
    local=ipaddress.ip_interface(plan[side+"_address"])
    remote=ipaddress.ip_interface(plan[peer+"_address"])
    commands=["enable","configure terminal","hostname "+plan[side],
              "interface GigabitEthernet"+plan[side+"_port"],
              f"ip address {local.ip} {local.netmask}","no shutdown","end",
              "show ip interface brief","show cdp neighbors","ping "+str(remote.ip)]
    (folder/(side+".txt")).write_text("\n".join(commands)+"\n",encoding="utf8")
group=plan["group"]
commands=["enable","configure terminal","hostname "+plan["switch"],"vlan "+group,"exit"]
for side in ["left","right"]:
    commands.extend(["interface GigabitEthernet"+plan["switch_"+side],
                     "switchport mode access","switchport access vlan "+group,
                     "no shutdown","exit"])
commands.extend(["end","show vlan brief","show cdp neighbors"])
(folder/"switch.txt").write_text("\n".join(commands)+"\n",encoding="utf8")
print("Review left.txt, switch.txt and right.txt in the design folder.")
