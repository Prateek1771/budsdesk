"""Smart Dial as an input device (Focus / Play modes).

The buds send no raw dial events. Probed on a B172 (fw 1.0.1.74), this is what reaches the PC:
  rotate         -> AVRCP volume: the system volume moves ~6% per click   -> read here, then put back
  single/double  -> AVRCP play-pause / next: the OS media session         -> caught by the UI (Media Session API)
  hold           -> nothing, unless mapped to "Low lag": the flip is read over RFCOMM -> read here, then put back
  triple, double-hold, voice assistant -> never arrive
While armed the dial map is forced to single=play/pause, double=next, hold=low lag. The original map is kept on
disk (`store`) until it is restored, so a crash while armed can't leave the user's dial remapped.
"""
import functools
import threading
import time

STEP = 0.0625  # one dial click of AVRCP volume (16 steps)
ARMED_MAP = {(1, 1): 2, (1, 2): 9, (1, 7): 17}  # (button, type) -> action
ECHO = 0.8  # s: latency replies this soon after our own restore are its echo, not a new hold


def dial_map(state):
    return {(g["button"], g["type"]): g["action"] for g in state.get("gestures", []) if g["device"] == 4}


def _locked(fn):  # buds thread (on_state), volume watcher (on_volume) and API thread (arm/disarm) all call in
    @functools.wraps(fn)
    def run(self, *a):
        with self._lk:
            return fn(self, *a)
    return run


class Capture:
    def __init__(self, set_volume, set_latency, set_gesture, emit, store=lambda m: None, pending=None, now=time.monotonic):
        """set_gesture(button, type, action); emit(name) with name in left/right/hold;
        store(list | None) persists the map to restore; pending = a map stored by an earlier run."""
        self._vol, self._lat, self._gest, self._emit, self._store, self._now = set_volume, set_latency, set_gesture, emit, store, now
        self.armed, self.remapped, self.base, self.latency, self._quiet = False, False, None, False, 0.0
        self._lk = threading.RLock()  # re-entrant: set_latency -> buds state push -> on_state on the same thread
        self.pending = {tuple(x[:2]): x[2] for x in pending} if pending else None

    @_locked
    def arm(self, level, state):
        """Start capturing. level = current system volume 0..1 (None: no volume backend -> no rotate events).
        Rotate is read from the system volume, which needs no RFCOMM link: it works even while the buds' control
        link is busy (phone) or still connecting. The remap (hold) is applied as soon as the link is up."""
        if self.armed:
            return False
        if level is not None:
            # keep one click of headroom so the dial can be read both ways at 0% / 100%
            self.base = min(max(level, STEP * 1.5), 1 - STEP * 1.5)
            if abs(self.base - level) > 0.005:
                self._vol(self.base)
        self.armed, self.remapped = True, False
        self._remap(state)
        return True

    def _remap(self, state):
        if self.remapped or state.get("status") != "connected" or not state.get("gestures"):
            return
        cur = dial_map(state)
        if not self.pending:  # an unrestored map from a crash wins: it's the user's real one
            self.pending = {k: cur[k] for k in ARMED_MAP if k in cur}
        self._store([[*k, a] for k, a in self.pending.items()])
        for k, a in ARMED_MAP.items():
            if cur.get(k) != a:
                self._gest(*k, a)
        self.latency, self.remapped, self._quiet = bool(state.get("latency")), True, self._now() + ECHO

    @_locked
    def disarm(self, state):
        if not self.armed:
            return
        self.armed, self.remapped, self.base = False, False, None
        self.on_state(state)  # restores now if connected, else on the next connect

    @_locked
    def on_volume(self, level):
        if not self.armed or self.base is None or level is None:
            return
        d = level - self.base
        if abs(d) < 0.01:  # our own restore coming back
            return
        for _ in range(max(1, round(abs(d) / STEP))):
            self._emit("right" if d > 0 else "left")
        self._vol(self.base)

    @_locked
    def on_state(self, state):
        """Every buds state push: catches the hold (low-lag flip) and restores a pending map when possible."""
        if self.armed:
            if not self.remapped:
                return self._remap(state)
            lat = bool(state.get("latency"))
            if lat != self.latency:
                if self._now() >= self._quiet:
                    self._emit("hold")
                self._quiet = self._now() + ECHO
                self._lat(self.latency)
                state["latency"] = self.latency  # the UI shouldn't flash low lag on
            return
        if self.pending and state.get("status") == "connected" and state.get("gestures"):
            cur = dial_map(state)
            for k, a in self.pending.items():
                if cur.get(k) != a:
                    self._gest(*k, a)
            self.pending = None
            self._store(None)


if __name__ == "__main__":
    t = [0.0]
    vol, lat, gest, ev, disk = [], [], [], [], [None]
    c = Capture(vol.append, lat.append, lambda b, ty, a: gest.append((b, ty, a)), ev.append, lambda m: disk.__setitem__(0, m), now=lambda: t[0])
    st = {"status": "connected", "latency": False, "gestures": [
        {"device": 4, "button": 1, "type": 1, "action": 2}, {"device": 4, "button": 1, "type": 2, "action": 9},
        {"device": 4, "button": 1, "type": 7, "action": 1}, {"device": 4, "button": 1, "type": 10, "action": 23},
        {"device": 2, "button": 1, "type": 7, "action": 10}]}
    assert c.arm(0.5, st) and gest == [(1, 7, 17)] and vol == [] and sorted(disk[0]) == [[1, 1, 2], [1, 2, 9], [1, 7, 1]]
    c.on_volume(0.5625); assert ev == ["right"] and vol == [0.5]           # one click up -> right, volume put back
    c.on_volume(0.5); assert ev == ["right"]                                # our restore echo: ignored
    c.on_volume(0.375); assert ev == ["right", "left", "left"]              # two clicks in one sample
    t[0] = 5; c.on_state({**st, "latency": True}); assert ev[-1] == "hold" and lat == [False]
    t[0] = 5.3; c.on_state({**st, "latency": False}); assert ev.count("hold") == 1  # restore echo
    t[0] = 9; c.on_state({**st, "latency": True}); assert ev.count("hold") == 2
    gest.clear(); c.disarm({**st, "status": "disconnected"}); assert not c.armed and c.pending and disk[0]  # can't restore yet
    armed_st = {**st, "gestures": [dict(g, action=17) if g["type"] == 7 and g["device"] == 4 else g for g in st["gestures"]]}
    c.on_state(armed_st); assert gest == [(1, 7, 1)] and c.pending is None and disk[0] is None
    vol.clear(); c2 = Capture(vol.append, lat.append, lambda *a: None, ev.append, now=lambda: t[0])
    assert c2.arm(1.0, st) and vol == [1 - STEP * 1.5]                       # 100%: headroom for "right"
    c3 = Capture(vol.append, lat.append, lambda *a: None, ev.append, pending=[[1, 7, 11]], now=lambda: t[0])
    c3.arm(None, armed_st); assert c3.pending == {(1, 7): 11} and c3.base is None  # crash leftover wins; no audio backend
    c3.on_volume(0.9); assert ev.count("right") == 1
    # buds' control link busy (phone holds it): rotate still works from the volume, remap waits for the link
    gest.clear(); ev.clear(); vol.clear()
    c4 = Capture(vol.append, lat.append, lambda b, ty, a: gest.append((b, ty, a)), ev.append, now=lambda: t[0])
    assert c4.arm(0.5, {**st, "status": "unavailable", "gestures": []}) and c4.armed and not c4.remapped and gest == []
    c4.on_volume(0.5625); assert ev == ["right"] and vol == [0.5]
    t[0] = 20; c4.on_state({**st, "latency": True}); assert c4.remapped and gest == [(1, 7, 17)] and "hold" not in ev  # link up: remap, no false hold
    t[0] = 25; c4.on_state({**st, "latency": False}); assert ev[-1] == "hold"  # a hold flips it back
    c4.disarm(armed_st); assert not c4.armed and c4.pending is None and gest[-1] == (1, 7, 1)
    print("ok")
