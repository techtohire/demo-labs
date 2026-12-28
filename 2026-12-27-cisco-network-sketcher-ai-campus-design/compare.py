import json,sys,urllib.request,uuid
from check import check

def compare(expected,nodes,links):
    names={node["node_id"]:node["name"] for node in nodes}
    if len(names)!=3 or set(names.values())!={d for link in expected for d,_ in link}:
        raise ValueError("The device names differ.")
    actual=set()
    for link in links:
        ends=[]
        for end in link["nodes"]:
            if end["port_number"]!=0 or end["adapter_number"] not in (0,1):
                raise ValueError("Unexpected port number.")
            ends.append((names[end["node_id"]],"GigabitEthernet 0/"+str(end["adapter_number"])))
        actual.add(tuple(sorted(ends)))
    if len(links)!=len(expected) or actual!=expected:
        raise ValueError("Check the cable ends in the project.")
    print("Both project cables match the exported design.")

if __name__=="__main__":
    project=str(uuid.UUID(sys.argv[1]))
    def read(part):
        url="http://127.0.0.1:3080/v2/projects/"+project+part
        with urllib.request.urlopen(url,timeout=15) as result:
            return json.load(result)
    if not read("")["name"].startswith("network-sketcher-"):
        raise SystemExit("Use a dedicated network-sketcher- project.")
    compare(check(),read("/nodes"),read("/links"))
