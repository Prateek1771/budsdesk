"""Global keyboard shortcuts for scenes (issue #8).

Hotkeys(callback).set({"Ctrl+Alt+1": "coding-mood", ...}) -> {combo: "" (ok) | error text}; callback(scene_id) fires on press.
Windows: Win32 RegisterHotKey on a thread with its own message loop (ctypes, no dependency).
macOS (Carbon RegisterEventHotKey) and Linux (XGrabKey / Wayland GlobalShortcuts portal) report
available=False for now; the UI points to the CLI / budsdesk:// URL instead. Add them when someone needs it there.
"""
import re
import sys
import threading

MODS = {"ctrl": 0x2, "control": 0x2, "alt": 0x1, "option": 0x1, "shift": 0x4, "win": 0x8, "meta": 0x8, "cmd": 0x8, "super": 0x8}
NAMED = {"space": 0x20, "enter": 0x0D, "tab": 0x09, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "insert": 0x2D,
         "delete": 0x2E, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "pause": 0x13,
         "num0": 0x60, "num1": 0x61, "num2": 0x62, "num3": 0x63, "num4": 0x64, "num5": 0x65, "num6": 0x66, "num7": 0x67, "num8": 0x68, "num9": 0x69}


def parse(combo):
    """'Ctrl+Alt+1' -> (mods, vk), or None. Needs at least one modifier (a bare key would eat normal typing)."""
    parts = [p.strip().lower() for p in str(combo or "").split("+") if p.strip()]
    if len(parts) < 2 or any(p not in MODS for p in parts[:-1]):
        return None
    mods = 0
    for p in parts[:-1]:
        mods |= MODS[p]
    k = parts[-1]
    if re.fullmatch(r"[a-z0-9]", k):
        vk = ord(k.upper())
    elif re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", k):
        vk = 0x6F + int(k[1:])
    else:
        vk = NAMED.get(k)
    return (mods, vk) if vk else None


class Hotkeys:
    def __init__(self, callback):
        self._cb = callback
        self.available = sys.platform == "win32"
        self._want, self._result, self._ids = {}, {}, {}
        self._applied = threading.Event()
        self._tid = None
        if self.available:
            ready = threading.Event()
            threading.Thread(target=self._loop, args=(ready,), daemon=True, name="hotkeys").start()
            ready.wait(2)

    def set(self, binds):
        """Replace every registration. Returns {combo: ""} on success or {combo: "why not"}."""
        binds = {c: s for c, s in (binds or {}).items() if c}
        if not self.available:
            return {c: "Global shortcuts aren't supported on this system yet. Use the budsdesk:// link or --scene instead." for c in binds}
        import ctypes
        self._want = binds
        self._applied.clear()
        ctypes.windll.user32.PostThreadMessageW(self._tid, 0x8000 + 1, 0, 0)  # WM_APP+1: re-register on the loop thread
        self._applied.wait(2)
        return dict(self._result)

    def _loop(self, ready):
        import ctypes
        from ctypes import wintypes
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        msg = wintypes.MSG()
        u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # creates this thread's message queue
        self._tid = k32.GetCurrentThreadId()
        ready.set()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                sid = self._ids.get(msg.wParam, (None, None))[1]
                if sid:
                    try:
                        self._cb(sid)
                    except Exception:
                        pass
            elif msg.message == 0x8000 + 1:
                for i in list(self._ids):
                    u32.UnregisterHotKey(None, i)
                self._ids, self._result = {}, {}
                for n, (combo, sid) in enumerate(self._want.items(), 1):
                    p = parse(combo)
                    if not p:
                        self._result[combo] = "Use a modifier (Ctrl, Alt, Shift or Win) plus one key"
                    elif u32.RegisterHotKey(None, n, p[0] | 0x4000, p[1]):  # MOD_NOREPEAT
                        self._ids[n] = (combo, sid)
                        self._result[combo] = ""
                    else:
                        self._result[combo] = "Already used by another app or by Windows"
                self._applied.set()


if __name__ == "__main__":
    assert parse("Ctrl+Alt+1") == (0x3, 0x31) and parse("ctrl + shift + F5") == (0x6, 0x74) and parse("Win+Space") == (0x8, 0x20)
    assert parse("A") is None and parse("Ctrl+Bogus") is None and parse("Foo+A") is None and parse("") is None
    h = Hotkeys(print)
    if h.available:
        r = h.set({"Ctrl+Alt+Shift+F24": "x", "Q": "y"})
        assert r["Ctrl+Alt+Shift+F24"] == "" and r["Q"], r
        assert h.set({}) == {}
    print("ok; available:", h.available)
