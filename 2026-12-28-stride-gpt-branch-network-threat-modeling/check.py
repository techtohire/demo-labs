from urllib.request import urlopen
import json, os
base = os.environ["LM_STUDIO_ENDPOINT"]
with urlopen(base + "/v1/models", timeout=30) as reply:
    names = [item["id"] for item in json.load(reply)["data"]]
print("qwen4-uncensored:latest" in names)
