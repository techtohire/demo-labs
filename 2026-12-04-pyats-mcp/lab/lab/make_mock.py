import sys, yaml
# builds a mock_data yaml for iosxe with login+enable and a dict of enable commands
def build(hostname, cmds, path):
    base = {
      "general_login": {"prompt":"Username: ","commands":{"netops":{"new_state":"general_password"}}},
      "general_password": {"prompt":"Password: ","commands":{"labonly":{"new_state":"general_enable"}}},
    }
    en = {
      "term length 0":"","term width 0":"","terminal length 0":"","terminal width 0":"",
      "show version | include operating mode":"",
      "show version":"Cisco IOS XE Software, Version 17.09.04\ncisco CSR1000V (VXE) processor\n%s uptime is 2 hours\n" % hostname,
    }
    en.update(cmds)
    base["general_enable"]={"prompt":"%N#","commands":en}
    with open(path,"w") as f:
        yaml.safe_dump(base, f, default_flow_style=False, width=100000, sort_keys=False)
if __name__=="__main__":
    pass
