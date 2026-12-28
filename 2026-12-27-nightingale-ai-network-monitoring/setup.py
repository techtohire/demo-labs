import json, os, sys
from urllib.request import Request, urlopen

base = "http://127.0.0.1:23761/api/n9e"
headers = {"Content-Type":"application/json", "X-Language":"en_US"}

def api(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = Request(base + path, data, headers)
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    error = result.get("err") or result.get("error")
    if error:
        raise RuntimeError(error)
    return result.get("dat", result.get("data"))

login = api("/auth/login", {"username":"root", "password":os.environ["N9E_PASSWORD"]})
headers["Authorization"] = "Bearer " + login["access_token"]

if sys.argv[1] == "model":
    api("/ai-llm-configs", {
        "name":"Lab reader", "api_type":"openai",
        "api_url":os.environ["OPENAI_API_BASE"],
        "api_key":os.environ["MODEL_KEY"],
        "model":"qwen4-uncensored:latest", "enabled":True,
        "extra_config":{"timeout_seconds":900, "context_length":65536}
    })
    print("Saved Lab reader")
elif sys.argv[1] == "logs":
    api("/datasource/upsert", {
        "name":"Downloads", "plugin_type":"victorialogs",
        "plugin_type_name":"VictoriaLogs", "category":"logging",
        "status":"enabled", "cluster_name":"default",
        "settings":{"victorialogs.addr":"http://journal:9428",
                    "victorialogs.timeout":10000,
                    "victorialogs.max_query_rows":500,
                    "victorialogs.cluster_name":"default"}
    })
    print("Saved Downloads")
elif sys.argv[1] == "charts":
    charts = []
    for index, host in enumerate(["west", "east"]):
        query = 'rate(net_bytes_recv{ident="' + host + '",interface="eth0"}[30s])'
        key = str(index + 1)
        charts.append({
            "id":key, "name":host + " received bytes per second",
            "type":"timeseries", "version":"3.0.0",
            "layout":{"i":key, "x":12*index, "y":0, "w":12, "h":11},
            "datasourceCate":"prometheus", "datasourceValue":1,
            "targets":[{"refId":"A", "expr":query, "legend":host, "step":5}],
            "custom":{"scaleDistribution":{"type":"linear"}, "drawStyle":"lines",
                      "lineWidth":3, "fillOpacity":0.12, "stack":"off"},
            "options":{"legend":{"displayMode":"table","placement":"bottom"},
                       "standardOptions":{"decimals":1}}
        })
    board = {"version":"3.0.0", "panels":charts, "var":[]}
    api("/busi-group/1/boards", {"name":"Link check", "configs":json.dumps(board)})
    print("Saved Link check")
