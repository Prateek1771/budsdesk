"""Which app is in front (auto mode: switch BudsDesk's mode by the app you're using).

Windows: GetForegroundWindow -> process image name + window title, polled once a second (no hook, no permissions).
Our own window is skipped, so opening BudsDesk to edit the rules doesn't count as "the app in front".
Windows only; macOS (NSWorkspace.frontmostApplication) and X11 (_NET_ACTIVE_WINDOW) when asked.
"""
import os
import sys
import threading
import time


class Foreground:
    def __init__(self):
        self.available = sys.platform == "win32"
        self.last = None  # the last app in front that wasn't BudsDesk

    def current(self):
        """{"exe": "Code.exe", "title": "..."} for the window in front, None for ours / none / unknown."""
        if not self.available:
            return None
        import ctypes
        from ctypes import wintypes as W
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        h = u.GetForegroundWindow()
        if not h:
            return None
        pid = W.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == os.getpid():
            return None
        n = u.GetWindowTextLengthW(h)
        t = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, t, n + 1)
        exe = ""
        ph = k.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION: works for elevated apps too
        if ph:
            buf, size = ctypes.create_unicode_buffer(520), W.DWORD(520)
            if k.QueryFullProcessImageNameW(ph, 0, buf, ctypes.byref(size)):
                exe = os.path.basename(buf.value)
            k.CloseHandle(ph)
        if not exe and not t.value:
            return None
        return {"exe": exe, "title": t.value[:200]}

    def watch(self, callback, period=1.0):
        """Daemon thread: callback(app) whenever a different app (or window title) comes to the front."""
        if not self.available:
            return

        def loop():
            while True:
                try:
                    cur = self.current()
                except Exception:
                    cur = None
                if cur and cur != self.last:
                    self.last = cur
                    try:
                        callback(cur)
                    except Exception:
                        pass
                time.sleep(period)
        threading.Thread(target=loop, daemon=True, name="foreground").start()


if __name__ == "__main__":
    f = Foreground()
    cur = f.current()
    assert cur is None or (isinstance(cur["exe"], str) and isinstance(cur["title"], str)), cur
    print("ok; in front:", cur and cur["exe"])
