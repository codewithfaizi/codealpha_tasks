# usage: python load_test.py http://127.0.0.1:5002 --users 30 --seconds 15
import argparse
import json
import threading
import time
import urllib.request
import urllib.error

parser = argparse.ArgumentParser()
parser.add_argument("url")
parser.add_argument("--users", type=int, default=30)
parser.add_argument("--seconds", type=int, default=15)
args = parser.parse_args()

base = args.url.rstrip("/")
paths = ["/health", "/routes", "/quote?route_id=1&from_stop_id=1&to_stop_id=7&pass_type=single&rider_type=adult"]

lock = threading.Lock()
done = {"ok": 0, "fail": 0}
times = []
servers = {}
stop_at = time.time() + args.seconds


def worker(n):
    i = n
    while time.time() < stop_at:
        path = paths[i % len(paths)]
        i += 1
        start = time.time()
        try:
            with urllib.request.urlopen(base + path, timeout=10) as r:
                data = json.loads(r.read())
                good = r.status == 200
                name = data.get("server") if isinstance(data, dict) else None
        except (urllib.error.URLError, OSError, ValueError):
            good, name = False, None
        took = time.time() - start
        with lock:
            done["ok" if good else "fail"] += 1
            times.append(took)
            if name:
                servers[name] = servers.get(name, 0) + 1


threads = [threading.Thread(target=worker, args=(n,)) for n in range(args.users)]
for t in threads:
    t.start()
for t in threads:
    t.join()

total = done["ok"] + done["fail"]
times.sort()
print("users:", args.users, "| seconds:", args.seconds)
print("requests:", total, "| failed:", done["fail"])
print("requests per second:", round(total / args.seconds, 1))
if times:
    print("average response: %.0f ms" % (sum(times) / len(times) * 1000))
    print("95th percentile: %.0f ms" % (times[int(len(times) * 0.95) - 1] * 1000))
print("servers that answered /health:", servers or "none")
