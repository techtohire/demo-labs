# edge-api - a minimal network-facing service (bound to loopback in the lab)
from flask import Flask, request, jsonify
import requests, yaml
app = Flask(__name__)
@app.get("/health")
def health(): return jsonify(status="ok")
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8080)
