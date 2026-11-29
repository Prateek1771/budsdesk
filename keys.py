"""Synthetic key presses for "Any game" in Play mode: the Smart Dial drives whatever window is in front.

Windows: SendInput with hardware scan codes (DirectInput / raw-input games ignore virtual-key-only input).
Windows only for now; macOS (CGEventPost + Accessibility permission) and Linux (uinput / xdotool) when asked.
Windows won't deliver synthetic input to apps running as administrator (UIPI) unless BudsDesk is elevated too.
"""
import queue
import sys
import threading
import time

# name -> (scan code, extended)
SC = {"Left": (0x4B, True), "Right": (0x4D, True), "Up": (0x48, True), "Down": (0x50, True),
      "Space": (0x39, False), "Enter": (0x1C, False), "Esc": (0x01, False), "Tab": (0x0F, False), "Backspace": (0x0E, False),
      "Shift": (0x2A, False), "Ctrl": (0x1D, False), "Alt": (0x38, False), "PageUp": (0x49, True), "PageDown": (0x51, True),
      "Home": (0x47, True), "End": (0x4F, True)}
for row, first in (("QWERTYUIOP", 0x10), ("ASDFGHJKL", 0x1E), ("ZXCVBNM", 0x2C), ("1234567890", 0x02)):
    SC.update({ch: (first + i, False) for i, ch in enumerate(row)})
SC.update({f"F{i}": (0x3A + i, False) for i in range(1, 11)})
NAMES = list(SC)

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes as W

    class _KI(ctypes.Structure):
        _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class _INPUT(ctypes.Structure):  # the union padded to MOUSEINPUT, its largest member: SendInput rejects other sizes
        _fields_ = [("type", W.DWORD), ("ki", _KI), ("_pad", ctypes.c_byte * 8)]


class Keys:
    def __init__(self, tap_ms=40):
        self.available = sys.platform == "win32"
        self._q, self._tap = queue.Queue(), tap_ms / 1000
        if self.available:
            threading.Thread(target=self._loop, daemon=True, name="keys").start()

    def tap(self, name):
        """Queue one press + release (in order, off the caller's thread). False for an unknown key / no backend."""
        if not self.available or name not in SC:
            return False
        self._q.put(name)
        return True

    def _loop(self):
        send = ctypes.windll.user32.SendInput

        def key(sc, ext, up):
            flags = 0x0008 | (0x0001 if ext else 0) | (0x0002 if up else 0)  # SCANCODE | EXTENDEDKEY | KEYUP
            i = _INPUT(type=1, ki=_KI(0, sc, flags, 0, 0))
            send(1, ctypes.byref(i), ctypes.sizeof(_INPUT))

        while True:
            sc, ext = SC[self._q.get()]
            key(sc, ext, False)
            time.sleep(self._tap)  # games poll input once a frame: a zero-length tap can be missed
            key(sc, ext, True)


if __name__ == "__main__":
    assert SC["A"] == (0x1E, False) and SC["Z"] == (0x2C, False) and SC["1"] == (0x02, False) and SC["0"] == (0x0B, False)
    assert SC["F10"] == (0x44, False) and SC["Left"][1] and not SC["Space"][1] and len(set(SC.values())) == len(SC)
    k = Keys()
    assert not k.tap("Nope")
    if sys.platform == "win32":
        assert ctypes.sizeof(_INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28), ctypes.sizeof(_INPUT)
    print("ok; available:", k.available)
