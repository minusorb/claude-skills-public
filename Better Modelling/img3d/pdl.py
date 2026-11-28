"""Parallel ranged download (HF throttles each connection to ~1 MB/s): python pdl.py URL OUT [conns]"""
import os, sys, threading, urllib.request
url, out = sys.argv[1], sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 24
req = urllib.request.Request(url, method="HEAD")
r = urllib.request.urlopen(req)
size = int(r.headers["Content-Length"])
final = r.geturl()
os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
with open(out, "wb") as f:
    f.truncate(size)
step = 8 << 20
chunks = [(s, min(s + step, size) - 1) for s in range(0, size, step)]
lock = threading.Lock()
done = [0]
def work():
    while True:
        with lock:
            if not chunks: return
            a, b = chunks.pop(0)
        for _ in range(8):
            try:
                rq = urllib.request.Request(final, headers={"Range": f"bytes={a}-{b}"})
                data = urllib.request.urlopen(rq, timeout=60).read()
                if len(data) != b - a + 1: raise IOError("short")
                with open(out, "r+b") as f:
                    f.seek(a); f.write(data)
                with lock: done[0] += len(data)
                break
            except Exception as e:
                err = e
        else:
            raise SystemExit(f"FAILED {a}-{b} {err}")
ts = [threading.Thread(target=work) for _ in range(N)]
[t.start() for t in ts]; [t.join() for t in ts]
print("PDL_DONE", out, done[0], size)
