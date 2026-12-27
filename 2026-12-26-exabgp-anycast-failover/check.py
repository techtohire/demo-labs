import time
from pathlib import Path
from urllib.request import urlopen

VIP = "203.0.113.80"
INTERVAL, TIMEOUT = 1, 0.5
FAILURES, SUCCESSES = 2, 3
log = open("/tmp/check.log", "a", buffering=1)
Path("/tmp/check.pid").write_text(str(__import__("os").getpid()))


def probe():
    port = 8081 if Path("/tmp/wrong-port").exists() else 8080
    try:
        with urlopen(f"http://{VIP}:{port}/health", timeout=TIMEOUT) as r:
            return r.status == 200
    except OSError as error:
        print(time.strftime("%T"), port, error, file=log)
        return False


announced = False
count = 0
while True:
    healthy = probe()
    count = count + 1 if healthy != announced else 0
    threshold = SUCCESSES if healthy else FAILURES
    if count:
        print(time.strftime("%T"), "UP" if healthy else "DOWN",
              f"{count}/{threshold}", file=log)
    if count >= threshold:
        action = "announce" if healthy else "withdraw"
        command = f"{action} route {VIP}/32 next-hop self"
        print(command, flush=True)
        print(time.strftime("%T"), command, file=log)
        announced, count = healthy, 0
    time.sleep(INTERVAL)
