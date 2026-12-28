"""Run inside Shop. Make five real requests."""
import time, urllib.request
for _ in range(5):
    start = time.perf_counter()
    with urllib.request.urlopen("http://localhost:8000/order",timeout=12) as reply:
        number = reply.read().decode()
        elapsed = (time.perf_counter()-start)*1000
        print(reply.status,number,round(elapsed,1),"milliseconds",flush=True)
    time.sleep(0.5)
