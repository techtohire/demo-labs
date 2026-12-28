#!/usr/bin/env python3
"""configs/submit_models.py — Builds Benign & Simulated Poisoned ML Pickles and Submits to Model-Gate-Registry."""
import base64
import json
import os
import pickle
import sys
import urllib.error
import urllib.request

GATE_URL = os.environ.get("MODEL_GATE_URL", "http://172.16.87.10:8080")
TOKEN = os.environ.get("MODEL_GATE_TOKEN", "FicklingMLGateToken2026")


class SimulatedPoisonedModel:
    """Harmless lab simulation of a malicious __reduce__ ML checkpoint (never executed by Fickling!)."""
    def __reduce__(self):
        return (os.system, ("echo SIMULATED_PICKLE_RCE_BLOCKED",))


def post_model(model_name: str, raw: bytes, auth: bool = True) -> tuple[int, dict]:
    body = json.dumps({"model_name": model_name, "pickle_b64": base64.b64encode(raw).decode()}).encode()
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(f"{GATE_URL}/scan-model", data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def main():
    mode = sys.argv[1]
    clean_bytes = pickle.dumps({
        "model": "net-anomaly-ids-v2",
        "weights": [0.14, -0.38, 0.91, 0.05],
        "threshold": 0.78,
        "features": ["pps", "syn_ratio", "unique_dports", "bytes_out"],
    })
    poison_bytes = pickle.dumps(SimulatedPoisonedModel())

    if mode == "unauth":
        code, body = post_model("unauth-model.pkl", clean_bytes, auth=False)
        print(json.dumps({"http": code, "body": body}))
    elif mode == "poisoned":
        code, body = post_model("poisoned-ids-model.pkl", poison_bytes, auth=True)
        print(json.dumps({"http": code, "body": body}))
    elif mode == "clean":
        code, body = post_model("clean-ids-model.pkl", clean_bytes, auth=True)
        print(json.dumps({"http": code, "body": body}))
    elif mode == "ledger":
        req = urllib.request.Request(f"{GATE_URL}/ledger", headers={"Authorization": f"Bearer {TOKEN}"})
        with urllib.request.urlopen(req, timeout=15) as r:
            print(r.read().decode())


if __name__ == "__main__":
    main()
