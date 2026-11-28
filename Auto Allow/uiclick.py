import os
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import win32api
import win32clipboard
import win32con
import win32gui

OFF_FLAG = os.path.join(os.path.expanduser("~"), ".claude", "autoallow", "disabled")


def enabled():
    return not os.path.exists(OFF_FLAG)


def windows():
    result = []
    def visit(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            name = win32gui.GetWindowText(hwnd)
            if name:
                result.append((hwnd, name))
    win32gui.EnumWindows(visit, None)
    return result


def find_window(query):
    exact = [(h, n) for h, n in windows() if query.lower() == n.lower()]
    if exact:
        return exact[0]
    partial = [(h, n) for h, n in windows() if query.lower() in n.lower()]
    if partial:
        return partial[0]
    raise RuntimeError("window not found: " + query)


def focus(hwnd):
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
        win32gui.SetForegroundWindow(hwnd)
        win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.25)


def click(x, y, double=False):
    sx, sy = win32api.GetCursorPos()
    for i in range(1, 16):
        win32api.SetCursorPos((sx + (x - sx) * i // 15, sy + (y - sy) * i // 15))
        time.sleep(0.02)
    # consent buttons (OAuth Authorize) reject clicks that arrive before the pointer has rested on them
    time.sleep(1.2)
    count = 2 if double else 1
    for _ in range(count):
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        time.sleep(0.08)


def clip_get():
    win32clipboard.OpenClipboard()
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        return ""
    finally:
        win32clipboard.CloseClipboard()


def clip_set(text):
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    finally:
        win32clipboard.CloseClipboard()


def main():
    if not enabled():
        print("ERROR: Auto Allow is off")
        return 1
    args = sys.argv[1:]
    if not args:
        print("usage: uiclick.py windows | focus <name> | click <x> <y> | dblclick <x> <y> | clip | setclip <text> | find <name>")
        return 1
    command = args[0]
    if command == "windows":
        for _, name in windows():
            print(name)
    elif command == "find":
        hwnd, name = find_window(" ".join(args[1:]))
        print(str(hwnd) + " | " + name)
    elif command == "focus":
        hwnd, name = find_window(" ".join(args[1:]))
        focus(hwnd)
        print("focused: " + name)
    elif command in ("click", "dblclick"):
        x, y = int(args[1]), int(args[2])
        if len(args) > 3:
            hwnd, name = find_window(args[3])
            focus(hwnd)
            print("focused: " + name)
        click(x, y, command == "dblclick")
        print("clicked: " + str(x) + "," + str(y))
    elif command == "clip":
        print(clip_get())
    elif command == "setclip":
        clip_set(" ".join(args[1:]))
        print("clipboard set")
    else:
        print("ERROR: unknown command " + command)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("ERROR: " + str(exc))
        sys.exit(1)
