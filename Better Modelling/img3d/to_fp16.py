"""Rewrite a .safetensors file as fp16 one tensor at a time (no full load: works with low commit memory (small or no page file))."""
import json, struct, sys
import numpy as np
src, dst = sys.argv[1], sys.argv[2]
with open(src, "rb") as f:
    n = struct.unpack("<Q", f.read(8))[0]
    h = json.loads(f.read(n)); base = 8 + n
    meta = h.pop("__metadata__", None)
    keys = sorted(h, key=lambda k: h[k]["data_offsets"][0])
    out_h, off = {}, 0
    for k in keys:
        dt = h[k]["dtype"]; cnt = int(np.prod(h[k]["shape"])) if h[k]["shape"] else 1
        nd = "F16" if dt in ("F32", "BF16", "F16") else dt
        size = cnt * 2 if nd == "F16" else h[k]["data_offsets"][1] - h[k]["data_offsets"][0]
        out_h[k] = {"dtype": nd, "shape": h[k]["shape"], "data_offsets": [off, off + size]}; off += size
    if meta: out_h["__metadata__"] = meta
    hb = json.dumps(out_h).encode(); hb += b" " * ((8 - len(hb) % 8) % 8)
    with open(dst, "wb") as g:
        g.write(struct.pack("<Q", len(hb))); g.write(hb)
        for k in keys:
            a, b = h[k]["data_offsets"]; f.seek(base + a); raw = f.read(b - a); dt = h[k]["dtype"]
            if dt == "F32": raw = np.frombuffer(raw, np.float32).astype(np.float16).tobytes()
            elif dt == "BF16": raw = (np.frombuffer(raw, np.uint16).astype(np.uint32) << 16).view(np.float32).astype(np.float16).tobytes()
            g.write(raw)
print("FP16_DONE", dst)
