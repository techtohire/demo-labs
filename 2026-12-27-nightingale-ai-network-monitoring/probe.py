import subprocess, time, json, urllib.request

address = "http://journal:9428/insert/jsonline"
while True:
    check = subprocess.run(
        ["curl", "-fsS", "-m", "2", "http://east:8000/file"],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    message = check.stderr.strip() or "Download succeeded"
    print(message, flush=True)
    event = {"host": "west", "target": "east", "_msg": message}
    body = json.dumps(event).encode() + b"\n"
    request = urllib.request.Request(address, body, {"Content-Type":"application/json"})
    urllib.request.urlopen(request, timeout=5).close()
    time.sleep(3)
