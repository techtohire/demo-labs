"""Check a fresh single replay using the three loopback APIs."""
import json
import time
from urllib.parse import urlencode
from urllib.request import urlopen


def get(port, path, **params):
    url = f"http://127.0.0.1:{port}{path}?" + urlencode(params)
    with urlopen(url, timeout=10) as reply:
        return json.load(reply)


dashboard = get(13000, "/api/dashboards/uid/suricata-secops")["dashboard"]
assert dashboard["title"] == "Suricata SecOps Overview"
assert len(dashboard["panels"]) == 9
print("Grafana:", dashboard["title"])
end = time.time_ns()
window = dict(start=end - 3600 * 10**9, end=end, limit=1000)
base = "/loki/api/v1/query"
for kind, expected in dict(alert=55, dns=66, http=50, tls=25, flow=192).items():
    selector = '{job="suricata",event_type="' + kind + '"}'
    streams = get(13100, base + "_range", query=selector, **window)["data"]["result"]
    count = sum(len(s["values"]) for s in streams)
    print("Loki", kind, count)
    assert count == expected, (kind, expected, count)

for panel in dashboard["panels"]:
    target = panel["targets"][0]
    expr = target["expr"].replace("$__range", "1h")
    if target["instant"]:
        rows = get(13100, base, query=expr, time=end)["data"]["result"]
    else:
        rows = get(13100, base + "_range", query=expr, step=15, **window)["data"]["result"]
    assert rows, panel["title"]
    if panel["type"] == "stat":
        value = int(rows[0]["value"][1])
        assert value == [55, 43, 5, 388][panel["id"] - 1], value
    elif panel["type"] == "table":
        value = {row["metric"]["sid"]: int(row["value"][1]) for row in rows}
        assert value == dict(zip(map(str, range(1000001, 1000006)), [20, 7, 13, 10, 5]))
        assert all(row["metric"]["signature"] for row in rows)
    else:
        value = f"{len(rows)} series or streams"
    print(panel["title"], value)

alerts = get(15636, "/api/alerts", size=100)["events"]
ids = {row["_source"]["alert"]["signature_id"] for row in alerts}
print("EveBox alert groups", len(alerts), "SIDs", sorted(ids))
assert ids == set(range(1000001, 1000006))
