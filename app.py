"""BudsDesk: desktop controller for Nothing / CMF earbuds & headphones (Windows, macOS, Linux).

pywebview window (WebView2 / WKWebView / Qt WebEngine) + optional tray icon.
"""
import json
import os
import sys

if sys.platform == "linux":
    # Qt WebEngine needs working EGL/OpenGL, which fails on many setups (NVIDIA + Wayland, VMs, WSL), leaving no
    # window at all (issue #1). This small UI renders fine on the CPU, so default to software; BUDSDESK_GPU=1 opts out.
    # setdefault: anything the user exports wins.
    if os.environ.get("BUDSDESK_GPU") != "1":
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
        os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")
    os.environ.setdefault("QT_QPA_PLATFORM", "wayland;xcb")  # fall back to XWayland if native Wayland can't start

import webview

import audio
import buds
import dial as diallib
import fgapp
import focus as focuslib
import hotkeys
import keys as keyslib
import localserver
import nowplaying
import platform_bt
import scenes as sceneslib

APP = "BudsDesk"
HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def prefs_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    d = os.path.join(base, APP if sys.platform != "linux" else APP.lower())
    os.makedirs(d, exist_ok=True)
    old = os.path.join(os.environ.get("APPDATA", ""), "CMFControl", "layout.json")  # pre-rename location
    new = os.path.join(d, "layout.json")
    if sys.platform == "win32" and os.path.exists(old) and not os.path.exists(new):
        os.replace(old, new)
    return d


PREFS_DIR = prefs_dir()
LAYOUT, DEVICE = os.path.join(PREFS_DIR, "layout.json"), os.path.join(PREFS_DIR, "device.json")
FOCUS, FOCUS_DAY = os.path.join(PREFS_DIR, "focus.json"), os.path.join(PREFS_DIR, "focus_day.json")
DIAL = os.path.join(PREFS_DIR, "dial.json")  # the user's dial map while Focus/Play mode has it remapped
SCENES, IPC = os.path.join(PREFS_DIR, "scenes.json"), os.path.join(PREFS_DIR, ".ipc")  # .ipc: {port, token} of the running app
MEDIA_DIR = os.path.join(PREFS_DIR, "media")  # user images/videos for the media tile (#5), served at /media/
MEDIA_TYPES = {"image": ("Images (*.jpg;*.jpeg;*.png;*.gif;*.webp;*.avif)",), "video": ("Videos (*.mp4;*.webm;*.mov;*.m4v)",)}


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)  # atomic: a crash mid-write can't corrupt the file


class Session:
    """Owns the one live Buds connection; can switch to another paired device."""

    def __init__(self, on_change):
        self.on_change, self.b, self.devices = on_change, None, []

    def scan(self):
        self.devices = platform_bt.paired_devices()
        return self.devices

    def pick(self, mac=None):
        """argv/explicit mac > last used > first paired Nothing/CMF device."""
        last = (_read(DEVICE) or {}).get("mac")
        macs = [m for _, m in self.devices]
        mac = mac or (last if last in macs else None) or (macs[0] if macs else None)
        if not mac:
            return None
        if self.b:
            self.b.stop()
        name = next((n for n, m in self.devices if m == mac), "")
        self.b = buds.Buds(mac, name, self.on_change).start()
        _write(DEVICE, {"mac": mac, "name": name})
        return mac

    def state(self):
        if self.b:
            return self.b.state
        s = buds.new_state()
        s["status"] = "nodevice"
        return s


class Scenes:
    """The saved scenes + their hotkeys + the runner (#8). Every trigger ends in run(key)."""

    def __init__(self, runner, on_change=lambda: None):
        self.runner, self._changed = runner, on_change
        self.hk = hotkeys.Hotkeys(lambda sid: self.run(sid))
        self.list, self.hk_err = [], {}
        self.replace(_read(SCENES) or [], save=False)

    def replace(self, lst, save=True):
        self.list = sceneslib.clean_all(lst)
        binds = {}
        for sc in self.list:
            if sc["hotkey"]:
                binds.setdefault(sc["hotkey"], sc["id"])
        res = self.hk.set(binds)
        self.hk_err = {sc["id"]: "Used by another scene" if binds[sc["hotkey"]] != sc["id"] else res.get(sc["hotkey"], "")
                       for sc in self.list if sc["hotkey"]}
        if save:
            _write(SCENES, self.list)
        self._changed()
        return self.view()

    def view(self):
        return {"scenes": self.list, "hotkey_err": self.hk_err, "hotkeys": self.hk.available}

    def run(self, key, wait=False):
        sc = sceneslib.find(self.list, key)
        if not sc:
            return None
        if wait:
            return self.runner.run(sc)
        self.runner.run_async(sc)
        return True


class Api:
    def __init__(self, session: Session, volume: "audio.Volume", meter: "audio.Meter", np: "nowplaying.NowPlaying", focus: "focuslib.Focus",
                 scenes: Scenes):
        self._s, self._vol, self._meter, self._np, self._focus, self._sc = session, volume, meter, np, focus, scenes
        self._window = None  # set after create_window (needed for native file dialogs)
        self._dial = None  # (Capture, start_poll) set in main()
        self._keys = keyslib.Keys()  # Play mode "Any game": the dial types into the window in front
        self._fg = fgapp.Foreground()  # auto mode: which app is in front (watched from main())

    def fg_app(self):
        return self._fg.last

    def send_key(self, name):
        return self._keys.tap(str(name))

    # Smart Dial as an input (Focus / Play modes): rotate + hold are read here, presses by the UI's media session
    def dial_arm(self, on):
        cap, poll = self._dial
        st = self._s.state()
        if not on:
            cap.disarm(st)
            return False
        if not (st["model"]["features"].get("dial") and cap.arm((self._vol.get() or [None])[0], st)):
            return cap.armed
        poll()
        return True

    # scenes (#8): one-press multi-actions; the Deck tile, palette, Shortcuts sheet and tray all land here
    def scenes(self):
        return self._sc.view()

    def save_scenes(self, lst):
        return self._sc.replace(lst if isinstance(lst, list) else [])

    def run_scene(self, key, wait=False):
        """wait=True is the Test-run button: blocks and returns the per-step log."""
        return self._sc.run(str(key), bool(wait))

    def scene_template(self, i):
        return sceneslib.template(i, sceneslib.installed_apps())

    def apps(self):
        return sceneslib.installed_apps()

    def browse_app(self):
        if not self._window:
            return None
        types = ("Programs (*.exe;*.lnk;*.bat;*.cmd)", "All files (*.*)") if sys.platform == "win32" else ("All files (*.*)",)
        got = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=types) or []
        return got[0] if got else None

    def export_scenes(self):
        if not self._window:
            return False
        got = self._window.create_file_dialog(webview.SAVE_DIALOG, save_filename="budsdesk-scenes.json")
        path = got if isinstance(got, str) else (got[0] if got else None)
        if path:
            _write(path, self._sc.list)
        return bool(path)

    # widget library: share a whole layout (theme, tile order, sizes, which tiles are shown) as a .json file
    def export_layout(self, prefs):
        if not self._window or not isinstance(prefs, dict):
            return False
        got = self._window.create_file_dialog(webview.SAVE_DIALOG, save_filename="budsdesk-layout.json")
        path = got if isinstance(got, str) else (got[0] if got else None)
        if path:
            _write(path, prefs)
        return bool(path)

    def import_layout(self):
        """The file's layout if it looks like one (the UI merges it onto its defaults), else None."""
        if not self._window:
            return None
        got = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=("Layout (*.json)",)) or []
        data = _read(got[0]) if got else None
        return data if isinstance(data, dict) and ("order" in data or "tiles" in data) else None

    def import_scenes(self):
        """Adds the file's scenes after the current ones (clashing ids get a -2 suffix). Returns the new view."""
        if not self._window:
            return self._sc.view()
        got = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=("Scenes (*.json)",)) or []
        data = _read(got[0]) if got else None
        if isinstance(data, dict):
            data = data.get("scenes")
        if not isinstance(data, list):
            return self._sc.view()
        return self._sc.replace(self._sc.list + data)

    def _b(self):
        return self._s.b

    # prefs
    def prefs(self):
        return _read(LAYOUT)

    def save_prefs(self, prefs):
        _write(LAYOUT, prefs)

    def meta(self):
        return {"types": buds.GESTURE_TYPES, "actions": buds.ACTIONS, "generic_actions": buds.models.GENERIC_ACTIONS,
                "platform": sys.platform, "audio": self._vol.available,
                "levels": self._meter.available, "nowplaying": self._np.available,
                "keys": keyslib.NAMES if self._keys.available else [], "foreground": self._fg.available}

    # now playing tile (#6): whatever the OS media session reports, plus prev / play-pause / next
    def now_playing(self):
        return self._np.get()

    def np_cmd(self, name):
        self._np.cmd(str(name))  # NowPlaying.cmd ignores anything outside nowplaying.CMDS

    # focus timer (#7): the timer runs here (survives the window hidden to the tray); the tile only renders it
    def focus_state(self):
        return self._focus.state()

    def focus_cmd(self, name):
        if name not in focuslib.CMDS:
            return self._focus.state()
        st = self._focus.cmd(str(name))
        if name in ("add", "sub") and st["phase"] == "idle":  # the dial changed the focus length itself
            _write(FOCUS, st["cfg"])
        return st

    def focus_cfg(self, patch):
        st = self._focus.set_cfg(patch if isinstance(patch, dict) else {})
        _write(FOCUS, st["cfg"])
        return st

    # system volume (#2): the Smart Dial gauge mirrors it, dragging the gauge sets it
    def volume(self):
        v = self._vol.get()
        return {"v": v[0], "m": v[1]} if v else None

    def set_volume(self, level):
        self._vol.set(level)

    # media tile (#5): pick images/videos -> copied into MEDIA_DIR -> served by the local server at /media/<name>
    def pick_media(self, kind="image", multiple=False):
        import shutil, uuid
        if kind not in MEDIA_TYPES or not self._window:
            return []
        paths = self._window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=bool(multiple), file_types=MEDIA_TYPES[kind]) or []
        os.makedirs(MEDIA_DIR, exist_ok=True)
        out = []
        for src in paths:
            name = f"{uuid.uuid4().hex[:10]}{os.path.splitext(src)[1].lower()}"
            shutil.copyfile(src, os.path.join(MEDIA_DIR, name))
            out.append("/media/" + name)
        return out

    def forget_media(self, urls):
        """Delete copied files the media tile no longer uses (only names inside MEDIA_DIR)."""
        for u in urls or []:
            name = os.path.basename(str(u))
            if str(u).startswith("/media/") and name and os.path.isfile(os.path.join(MEDIA_DIR, name)):
                os.remove(os.path.join(MEDIA_DIR, name))

    # output level (#3 waves): latest (left, right) peak 0..1, sampled ~30 Hz off-thread; None = unavailable
    def levels(self):
        lv = self._meter.levels()
        return [round(lv[0], 3), round(lv[1], 3)] if lv else None

    def state(self):
        return self._s.state()

    # devices
    def devices(self):
        cur = self._b().mac if self._b() else None
        return [{"name": n, "mac": m, "current": m == cur} for n, m in self._s.scan()]

    def select(self, mac):
        self._s.pick(mac)
        return self.state()

    # device commands (no-ops when nothing is connected)
    def _do(self, fn, *a):
        if self._b():
            getattr(self._b(), fn)(*a)

    def anc(self, mode): self._do("set_anc", mode)
    def listening(self, idx): self._do("set_listening", int(idx))
    def custom_eq(self, bass, mid, treble): self._do("set_custom_eq", bass, mid, treble)
    def bass(self, on, level): self._do("set_bass", bool(on), level)
    def in_ear(self, on): self._do("set_in_ear", bool(on))
    def latency(self, on): self._do("set_latency", bool(on))
    def gesture(self, device, button, gtype, action): self._do("set_gesture", int(device), int(button), int(gtype), int(action))
    def ring(self, which): self._do("ring", which)


_lock_fd = None  # kept open for the process lifetime (POSIX flock)


def single_instance() -> bool:
    """Only one copy may run: the buds accept one RFCOMM controller, so a second copy just steals it."""
    global _lock_fd
    if sys.platform == "win32":
        import ctypes

        k32 = ctypes.windll.kernel32
        k32.CreateMutexW(None, False, "BudsDesk.SingleInstance")
        return k32.GetLastError() != 183  # ERROR_ALREADY_EXISTS
    import fcntl

    _lock_fd = open(os.path.join(PREFS_DIR, ".lock"), "w")
    try:
        fcntl.flock(_lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def forward(scene):
    """Second launch: hand the scene (or 'show the window') to the running app over its localhost IPC. True if it took it."""
    import urllib.parse
    import urllib.request
    info = _read(IPC) or {}
    if not info.get("port") or not info.get("token"):
        return False
    q = {"t": info["token"], **({"id": scene} if scene else {})}
    url = f"http://127.0.0.1:{int(info['port'])}/ipc/{'scene' if scene else 'show'}?{urllib.parse.urlencode(q)}"
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return r.status == 204
    except Exception:
        return False


def make_tray(window, session, quit_app, scenes=None, set_mode=None):
    """Tray icon on Windows/Linux. macOS: none (pystray and pywebview both need the main thread)."""
    if sys.platform == "darwin":
        return None
    if sys.platform == "linux":
        try:  # pystray's only working Linux tray is AppIndicator; its X11 fallback can't dock on Wayland (issue #1)
            import gi  # noqa: F401
        except ImportError:
            return None
        os.environ.setdefault("PYSTRAY_BACKEND", "appindicator")
    try:
        import pystray
        from PIL import Image
    except ImportError:
        return None
    img = Image.open(os.path.join(HERE, "ui", "tray.png"))  # logo small-size cut on its tile (docs/logo)

    def anc_item(label, mode):
        return pystray.MenuItem(label, lambda: session.b and session.b.set_anc(mode),
                                checked=lambda _: bool(session.b) and session.b.state["anc"] == mode, radio=True)

    icon = pystray.Icon("budsdesk", img, APP, pystray.Menu(
        pystray.MenuItem("Open", lambda: window.show(), default=True),
        pystray.MenuItem("Mode", pystray.Menu(*[pystray.MenuItem(label, (lambda m: lambda: set_mode(m))(m))
                                                for m, label in (("dash", "Dashboard"), ("focus", "Focus"), ("play", "Play"))]),
                         visible=bool(set_mode)),
        pystray.Menu.SEPARATOR,
        anc_item("Noise cancelling", "high"), anc_item("Transparency", "transparency"), anc_item("Off", "off"),
        pystray.Menu.SEPARATOR,
        # a callable Menu is re-evaluated each time the menu opens, so it always lists the current scenes
        pystray.MenuItem("Scenes", pystray.Menu(lambda: [pystray.MenuItem(f"{s['emoji']} {s['name']}", (lambda sid: lambda: scenes.run(sid))(s["id"]))
                                                          for s in scenes.list] or [pystray.MenuItem("No scenes yet", None, enabled=False)]),
                         visible=bool(scenes)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", quit_app),
    ))
    try:
        icon.run_detached()
    except Exception:  # no tray backend (e.g. Linux without AppIndicator)
        return None
    return icon


def main():
    scene_arg, mac_arg = sceneslib.parse_argv(sys.argv[1:])
    if not single_instance():
        forward(scene_arg)  # --scene / budsdesk:// -> run it in the running app; a plain relaunch -> bring its window up
        sys.exit(0)
    window = icon = cap = None
    quitting = False

    def on_change(state):
        if cap:
            cap.on_state(state)  # dial hold (low-lag flip) + restoring the user's dial map
        if window:
            try:
                window.evaluate_js(f"window.render && render({json.dumps(state)})")
            except Exception:
                pass  # window not ready / hidden
        if icon:
            bat = state["battery"]
            parts = [f"{k[0].upper()} {bat[k]['pct']}%" for k in ("left", "right", "case", "unit") if k in bat]
            icon.title = f"{state['model']['name']} — " + (" · ".join(parts) or state["status"])

    session = Session(on_change)
    session.scan()
    volume, meter = audio.Volume(), audio.Meter().start()
    # UI over http://127.0.0.1:<random> (not file://): YouTube embeds need a referrer (#5) and /media/ serves user files
    import secrets

    def on_ipc(action, q):  # server thread; only reachable with the per-run token from .ipc
        if action == "scene":
            return bool(sc.run(q.get("id", "")))
        if action == "show" and window:
            window.show()
            window.restore()
            return True
        return False
    token = secrets.token_urlsafe(24)
    server = localserver.LocalServer(os.path.join(HERE, "ui"), MEDIA_DIR, on_ipc, token)
    _write(IPC, {"port": server.port, "token": token})
    np = nowplaying.NowPlaying()
    saved = {"anc": None, "music": False}  # what the focus automations changed, so a break can put it back

    def on_focus_phase(old, new):
        if old == "focus":
            _write(FOCUS_DAY, focus.today)  # Focus mode's "today" stats
        b, cfg = session.b, focus.cfg
        live = b and b.state["status"] == "connected"
        if old == "idle" and new == "focus" and cfg["scene"]:  # "run a scene when focus starts" (#8)
            sc.run(cfg["scene"])
        if new == "focus":
            if cfg["anc"] and live and b.features["anc"] and saved["anc"] is None:
                saved["anc"] = b.state["anc"]
                b.set_anc("high")
            if saved["music"]:  # resume only what we paused
                saved["music"] = False
                np.cmd("toggle")
        else:  # a break, or reset to idle
            if saved["anc"] is not None:
                if live:
                    b.set_anc(saved["anc"])
                saved["anc"] = None
            if new != "idle" and cfg["music"]:
                cur = np.get()
                if cur and cur["playing"]:
                    np.cmd("toggle")
                    saved["music"] = True

    def on_focus(state):  # timer thread / api thread
        if window:
            try:
                window.evaluate_js(f"window.focusTick && focusTick({json.dumps(state)})")
            except Exception:
                pass
    def scene_media(cmd):  # "play" waits for a player to show up: the step before usually just opened one
        if cmd in ("next", "prev", "toggle"):
            return np.cmd(cmd)
        if not np.available:
            raise RuntimeError("no media service here")
        import time
        for _ in range(16):
            cur = np.get()
            if cur:
                if cur["playing"] != (cmd == "play"):
                    np.cmd("toggle")
                return cur.get("app") or ""
            if cmd == "pause":
                return "nothing playing"
            time.sleep(0.5)
        raise RuntimeError("no player showed up")

    def scene_anc(mode):
        b = session.b
        if not (b and b.state["status"] == "connected"):
            raise RuntimeError("buds not connected")
        f = b.features
        if mode not in ["off"] + f["anc_levels"] * bool(f["anc"]) + ["transparency"] * bool(f["transparency"]):
            raise ValueError(f"{mode} isn't supported by {b.state['model']['name']}")
        b.set_anc(mode)

    def on_scene_done(scene, log):
        if window:
            try:
                window.evaluate_js(f"window.sceneRan && sceneRan({json.dumps(scene['id'])}, {json.dumps(log)})")
            except Exception:
                pass

    def scenes_changed():
        if icon:
            try:
                icon.update_menu()
            except Exception:
                pass
    sc = Scenes(sceneslib.Runner(media_fn=scene_media, anc_fn=scene_anc, on_done=on_scene_done), scenes_changed)
    focus = focuslib.Focus(on_focus, on_focus_phase, _read(FOCUS), today=_read(FOCUS_DAY)).start()
    api = Api(session, volume, meter, np, focus, sc)

    def js(code):
        if window:
            try:
                window.evaluate_js(code)
            except Exception:
                pass

    def dial_poll():  # a hold flips low lag; the buds only report it when asked
        import threading
        import time

        def loop():
            while cap.armed and not quitting:
                if session.b:
                    session.b.send(buds.GET_LATENCY)
                time.sleep(0.3)
        threading.Thread(target=loop, daemon=True, name="dial-poll").start()

    def dial_store(m):
        if m:
            _write(DIAL, m)
        elif os.path.exists(DIAL):
            os.remove(DIAL)
    cap = diallib.Capture(volume.set, lambda on: session.b and session.b.set_latency(on),
                          lambda bt, ty, a: session.b and session.b.set_gesture(4, bt, ty, a),
                          lambda e: js(f"window.dialEvt && dialEvt('{e}')"), dial_store, _read(DIAL))
    api._dial = (cap, dial_poll)
    api._fg.watch(lambda a: js(f"window.fgApp && fgApp({json.dumps(a)})"))  # auto mode (rules live in the UI prefs)
    window = webview.create_window(APP, server.url + "/index.html", js_api=api,
                                   width=1060, height=860, min_size=(420, 560), background_color="#e7e8ec")
    api._window = window

    def quit_app():
        nonlocal quitting
        quitting = True
        cap.disarm(session.state())  # put the user's dial map back before the link closes
        if icon:
            icon.stop()
        if session.b:
            session.b.stop()
        window.destroy()

    def on_closing():
        if quitting or not icon:
            if session.b:
                session.b.stop()
            return True  # no tray: closing quits
        js("window.dialPause && dialPause()")  # hidden: give the dial (and media keys) back to the user's player
        window.hide()  # close button minimises to tray
        return False

    window.events.closing += on_closing

    def on_volume(level, muted):  # watcher thread; pushes only on change
        if cap:
            cap.on_volume(level)
        if window and level is not None:
            try:
                window.evaluate_js(f"window.volTick && volTick({level:.4f}, {str(bool(muted)).lower()})")
            except Exception:
                pass
    volume.watch(on_volume)

    def on_np(info):  # watcher thread; track / play-state change or a seek
        if window:
            try:
                window.evaluate_js(f"window.npTick && npTick({json.dumps(info)})")
            except Exception:
                pass
    np.watch(on_np)
    def set_mode(m):
        window.show()
        js(f"window.setMode && setMode('{m}')")
    icon = make_tray(window, session, quit_app, sc, set_mode)

    def on_start():
        session.pick(mac_arg)
        if scene_arg:  # launched by --scene / budsdesk:// with no copy running yet
            sc.run(scene_arg)
    webview.start(on_start,
                  **({"gui": "qt", "icon": os.path.join(HERE, "ui", "icon.png")} if sys.platform == "linux" else {}))
    # Linux: the bundle ships Qt (skip the GTK probe) and Qt takes a PNG window icon. Never pass icon= elsewhere:
    # on Windows pywebview hands it to System.Drawing.Icon, which only reads .ico and crashed v1.0.2 at launch.


if __name__ == "__main__":
    main()
