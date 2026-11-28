#!/usr/bin/env python
"""Small Cheat Engine for single-player games, driven from the command line so Claude can run it.

  trainer.py list [filter]                         running processes
  trainer.py scan  <process> <type> <value>        first scan (type: double, float, int32, int64, int16, byte)
  trainer.py next  <value>                         keep only addresses that now hold <value>
  trainer.py changed | unchanged | increased | decreased      unknown-value scans against the last read
  trainer.py show                                  candidates and their values now
  trainer.py set   <value> [address ...]           write once (all candidates when no address given)
  trainer.py freeze <value> [address ...]          keep writing it (infinite HP); runs until the game closes or Ctrl+C
  trainer.py unfreeze                              stop a running freeze

State lives in ~/.claude/ed/scan.json. Windows only (ReadProcessMemory / WriteProcessMemory).
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import struct
import subprocess
import sys
import time

import numpy as np

STATE_DIR = os.path.join(os.path.expanduser("~"), ".claude", "ed")
STATE = os.path.join(STATE_DIR, "scan.json")
FREEZE_PID = os.path.join(STATE_DIR, "freeze.pid")
TYPES = {"double": ("<f8", "d"), "float": ("<f4", "f"), "int64": ("<i8", "q"), "int32": ("<i4", "i"),
         "int": ("<i4", "i"), "int16": ("<i2", "h"), "byte": ("u1", "B")}

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
PROCESS_ALL = 0x0010 | 0x0020 | 0x0008 | 0x0400   # VM_READ | VM_WRITE | VM_OPERATION | QUERY_INFORMATION
MEM_COMMIT, MEM_PRIVATE = 0x1000, 0x20000
WRITABLE = {0x04, 0x40, 0x08, 0x80}              # READWRITE, EXECUTE_READWRITE, WRITECOPY, EXECUTE_WRITECOPY


class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p), ("AllocationProtect", wt.DWORD),
                ("PartitionId", wt.WORD), ("RegionSize", ctypes.c_size_t), ("State", wt.DWORD), ("Protect", wt.DWORD), ("Type", wt.DWORD)]


k32.OpenProcess.restype = wt.HANDLE
k32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(MBI), ctypes.c_size_t]
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.WriteProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]


def processes(flt=""):
    out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) > 1 and flt.lower() in parts[0].lower():
            rows.append((parts[0], int(parts[1])))
    return rows


def find_pid(name):
    if name.isdigit():
        return int(name)
    hits = [p for p in processes(name) if p[0].lower() in (name.lower(), name.lower() + ".exe")] or processes(name)
    if not hits:
        sys.exit(f"no running process matches '{name}'. Start the game first; `trainer.py list` shows what runs.")
    return hits[0][1]


def open_proc(pid):
    h = k32.OpenProcess(PROCESS_ALL, False, pid)
    if not h:
        sys.exit(f"cannot open process {pid} (error {ctypes.get_last_error()}); run the terminal as admin if the game runs as admin")
    return h


def regions(h):
    addr, mbi = 0, MBI()
    while k32.VirtualQueryEx(h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
        base, size = mbi.BaseAddress or 0, mbi.RegionSize
        if mbi.State == MEM_COMMIT and mbi.Type == MEM_PRIVATE and (mbi.Protect & 0xFF) in WRITABLE and not (mbi.Protect & 0x100):
            yield base, size
        addr = base + size
        if addr >= 0x7FFFFFFFFFFF:
            break


def read(h, addr, size):
    buf = (ctypes.c_char * size)()
    got = ctypes.c_size_t()
    if not k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, size, ctypes.byref(got)):
        return None
    return bytes(buf[:got.value])


def write(h, addr, data):
    got = ctypes.c_size_t()
    return bool(k32.WriteProcessMemory(h, ctypes.c_void_p(addr), data, len(data), ctypes.byref(got)))


def matches(arr, value, kind):
    if kind in ("double", "float"):
        return np.isclose(arr, value, rtol=0, atol=0.5 if kind == "float" else 1e-6)
    return arr == value


def save(state):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(STATE, "w") as fh:
        json.dump(state, fh)


def load():
    if not os.path.exists(STATE):
        sys.exit("no scan yet: run `trainer.py scan <process> <type> <value>` first")
    with open(STATE) as fh:
        return json.load(fh)


def first_scan(proc, kind, value):
    dtype, _ = TYPES[kind]
    pid = find_pid(proc)
    h = open_proc(pid)
    size = np.dtype(dtype).itemsize
    found, scanned = [], 0
    for base, rsize in regions(h):
        for off in range(0, rsize, 1 << 24):
            chunk = read(h, base + off, min(1 << 24, rsize - off))
            if not chunk:
                continue
            scanned += len(chunk)
            arr = np.frombuffer(chunk[: len(chunk) // size * size], dtype=dtype)
            idx = np.nonzero(matches(arr, float(value) if kind in ("double", "float") else int(float(value)), kind))[0]
            found += [base + off + int(i) * size for i in idx]
    vals = {str(a): float(value) for a in found}
    save({"pid": pid, "type": kind, "addrs": vals})
    print(f"pid {pid}: scanned {scanned / 1e6:.0f} MB, {len(found)} addresses hold {value} as {kind}")
    if len(found) > 40:
        print("too many: change the value in game (take damage, spend money), then `trainer.py next <new value>`")


def current(h, addrs, kind):
    dtype, fmt = TYPES[kind]
    size = np.dtype(dtype).itemsize
    out = {}
    for a in addrs:
        b = read(h, int(a), size)
        if b and len(b) == size:
            out[a] = struct.unpack("<" + fmt, b)[0]
    return out


def narrow(mode, value=None):
    st = load()
    h = open_proc(st["pid"])
    now = current(h, st["addrs"], st["type"])
    keep = {}
    for a, v in now.items():
        old = st["addrs"].get(a)
        ok = {"next": lambda: (abs(v - float(value)) < (0.5 if st["type"] == "float" else 1e-6)) if st["type"] in ("double", "float") else v == int(float(value)),
              "changed": lambda: v != old, "unchanged": lambda: v == old,
              "increased": lambda: v > old, "decreased": lambda: v < old}[mode]()
        if ok:
            keep[a] = v
    st["addrs"] = keep
    save(st)
    print(f"{len(keep)} addresses left")
    if 0 < len(keep) <= 20:
        show()


def show():
    st = load()
    h = open_proc(st["pid"])
    for a, v in list(current(h, st["addrs"], st["type"]).items())[:50]:
        print(f"  0x{int(a):X}  {v}")


def targets(st, args):
    return [str(int(x, 16)) if x.lower().startswith("0x") else x for x in args] or list(st["addrs"])


def set_value(value, addrs, loop=False):
    st = load()
    kind = st["type"]
    _, fmt = TYPES[kind]
    data = struct.pack("<" + fmt, float(value) if kind in ("double", "float") else int(float(value)))
    h = open_proc(st["pid"])
    addrs = targets(st, addrs)
    if loop and len(addrs) > 32:
        sys.exit(f"refusing to freeze {len(addrs)} addresses - narrow the scan first (change the value in game, then `next`)")
    if not loop:
        ok = sum(write(h, int(a), data) for a in addrs)
        print(f"wrote {value} to {ok}/{len(addrs)} addresses")
        return
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(FREEZE_PID, "w") as fh:
        fh.write(str(os.getpid()))
    print(f"freezing {len(addrs)} address(es) at {value}; `trainer.py unfreeze` or closing the game stops it", flush=True)
    try:
        while True:
            if not any([write(h, int(a), data) for a in addrs]):   # a list, so every address is written each tick
                print("game closed: freeze stopped")
                break
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        if os.path.exists(FREEZE_PID):
            os.remove(FREEZE_PID)


def unfreeze():
    if not os.path.exists(FREEZE_PID):
        return print("no freeze running")
    pid = open(FREEZE_PID).read().strip()
    subprocess.run(["taskkill", "/pid", pid, "/f"], capture_output=True)
    os.remove(FREEZE_PID)
    print("freeze stopped")


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        return print(__doc__)
    cmd = a[0]
    if cmd == "list":
        for name, pid in processes(a[1] if len(a) > 1 else ""):
            print(pid, name)
    elif cmd == "scan":
        if len(a) < 4 or a[2] not in TYPES:
            sys.exit("usage: trainer.py scan <process> <double|float|int32|int64|int16|byte> <value>")
        first_scan(a[1], a[2], a[3])
    elif cmd == "next":
        narrow("next", a[1])
    elif cmd in ("changed", "unchanged", "increased", "decreased"):
        narrow(cmd)
    elif cmd == "show":
        show()
    elif cmd == "set":
        set_value(a[1], a[2:])
    elif cmd == "freeze":
        set_value(a[1], a[2:], loop=True)
    elif cmd == "unfreeze":
        unfreeze()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
