"""Scenes (issue #8): one-press multi-actions, Stream Deck style ("Coding mood" = open VS Code + a playlist + play).

A scene is {id, name, emoji, hotkey, steps:[{type, value}]}. Step types:
  app    value = a path / .lnk / .app / .desktop id from installed_apps(), or Browse...
  url    value = http(s) or an app URI (spotify:playlist:..., vscode://...). file:/javascript:/data: are refused.
  media  value = play | pause | toggle | next | prev   (through the now-playing backend, #6)
  anc    value = off | transparency | high | ...        (through the live buds connection)
  delay  value = seconds (0.1..60)
Scenes only ever run what the user configured; triggers (tile, hotkey, palette, tray, CLI, URL) pick one by id or name.
"""
import os
import re
import subprocess
import sys
import threading
import time

STEPS = ("app", "url", "media", "delay", "anc")
MEDIA = ("play", "pause", "toggle", "next", "prev")
_BAD_SCHEMES = ("file", "javascript", "data", "vbscript", "ms-msdt", "search-ms")  # can run local code / exploit handlers

# app steps carry a `hint` (regex over installed app names) that template() resolves to a real target on this machine;
# url steps stay empty for the user's own playlist link
TEMPLATES = [
    {"name": "Coding mood", "emoji": "💻", "steps": [{"type": "app", "value": "", "hint": r"^(visual studio code|code)$"}, {"type": "url", "value": ""},
                                                     {"type": "delay", "value": 4}, {"type": "media", "value": "play"}]},
    {"name": "Gaming", "emoji": "🎮", "steps": [{"type": "anc", "value": "high"}, {"type": "app", "value": "", "hint": r"^(steam|epic games launcher|discord)$"}]},
    {"name": "Meeting", "emoji": "🎙️", "steps": [{"type": "media", "value": "pause"}, {"type": "anc", "value": "high"},
                                                  {"type": "app", "value": "", "hint": r"^(microsoft teams|zoom|zoom workplace)"}]},
    {"name": "Sleep", "emoji": "🌙", "steps": [{"type": "anc", "value": "high"}, {"type": "url", "value": ""}, {"type": "delay", "value": 4},
                                               {"type": "media", "value": "play"}]},
]


def template(i, apps):
    """TEMPLATES[i] with app hints filled from `apps` (installed_apps()) where something matches."""
    t = TEMPLATES[int(i)]
    steps = []
    for st in t["steps"]:
        st = dict(st)
        hint = st.pop("hint", None)
        if hint:
            st["value"] = next((a["target"] for a in apps if re.search(hint, a["name"], re.I)), "")
        steps.append(st)
    return {**t, "steps": steps}


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:40] or "scene"


def url_ok(u):
    m = re.match(r"^([a-z][a-z0-9+.-]*):", str(u).strip(), re.I)
    return bool(m) and len(m.group(1)) > 1 and m.group(1).lower() not in _BAD_SCHEMES  # len>1: C:\path is not a URL


def clean_step(st):
    if not isinstance(st, dict) or st.get("type") not in STEPS:
        return None
    t, v = st["type"], st.get("value", "")
    if t == "delay":
        try:
            v = max(0.1, min(60.0, float(v)))
        except (TypeError, ValueError):
            v = 1.0
    elif t == "media":
        v = v if v in MEDIA else "play"
    else:
        v = str(v or "").strip()[:2000]
        if t == "url" and v and not url_ok(v):
            v = ""
    return {"type": t, "value": v}


def clean(scene, taken=()):
    """Validate one scene from the UI / an import. A new or clashing id is derived from the name."""
    s = scene if isinstance(scene, dict) else {}
    name = str(s.get("name") or "Scene").strip()[:60] or "Scene"
    sid = slug(s.get("id") or name)
    base, n = sid, 2
    while sid in taken:
        sid, n = f"{base}-{n}", n + 1
    steps = [c for c in (clean_step(x) for x in (s.get("steps") or [])[:20]) if c]
    return {"id": sid, "name": name, "emoji": str(s.get("emoji") or "⚡")[:8], "hotkey": str(s.get("hotkey") or "")[:40], "steps": steps}


def clean_all(scenes):
    out = []
    for s in scenes if isinstance(scenes, list) else []:
        out.append(clean(s, {x["id"] for x in out}))
    return out


def find(scenes, key):
    """By id, else by name (case-insensitive): `--scene "Coding mood"` and `budsdesk://scene/coding-mood` both work."""
    key = str(key or "").strip()
    return next((s for s in scenes if s["id"] == key), None) or next((s for s in scenes if s["name"].lower() == key.lower()), None) \
        or next((s for s in scenes if s["id"] == slug(key)), None)


def parse_argv(argv):
    """-> (scene key or None, mac or None). Accepts --scene NAME, --scene=NAME, budsdesk://scene/<id>, or a MAC."""
    scene = mac = None
    it = iter(argv)
    for a in it:
        if a == "--scene":
            scene = next(it, None)
        elif a.startswith("--scene="):
            scene = a.split("=", 1)[1]
        elif a.lower().startswith("budsdesk://"):
            from urllib.parse import unquote, urlsplit
            u = urlsplit(a)
            if u.netloc.lower() == "scene":
                scene = unquote(u.path.strip("/")) or None
        elif re.fullmatch(r"([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}", a):
            mac = a
    return scene, mac


# ── launching ──
def _popen(args):
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=sys.platform != "win32")


def open_target(target, is_url=False):
    """Open an app (path / .lnk / .app / app name / .desktop id) or a URL with the OS default handler."""
    if sys.platform == "win32":
        os.startfile(target)  # .exe, .lnk, http(s), spotify:, ...
    elif sys.platform == "darwin":
        if is_url or os.path.exists(target):
            _popen(["open", target])
        else:
            _popen(["open", "-a", target])
    else:
        if is_url:
            _popen(["xdg-open", target])
        elif target.endswith(".desktop") and not os.path.isabs(target):
            _popen(["gtk-launch", target[:-8]])
        else:
            _popen([target])


def installed_apps():
    """[{name, target}] for the app picker, sorted by name. Best effort: an unreadable folder is skipped."""
    apps = {}
    if sys.platform == "win32":
        roots = [os.path.join(os.environ.get(v, ""), r"Microsoft\Windows\Start Menu\Programs") for v in ("APPDATA", "PROGRAMDATA")]
        for root in roots:
            for d, _, files in os.walk(root):
                for f in files:
                    name = f[:-4]
                    if f.lower().endswith(".lnk") and not re.search(r"uninstall|readme|help|website", name, re.I):
                        apps.setdefault(name.lower(), {"name": name, "target": os.path.join(d, f)})
    elif sys.platform == "darwin":
        for root in ("/Applications", "/System/Applications", os.path.expanduser("~/Applications")):
            try:
                for f in os.listdir(root):
                    if f.endswith(".app"):
                        apps.setdefault(f[:-4].lower(), {"name": f[:-4], "target": os.path.join(root, f)})
            except OSError:
                pass
    else:
        dirs = [os.path.expanduser("~/.local/share/applications"), "/usr/share/applications", "/usr/local/share/applications",
                "/var/lib/flatpak/exports/share/applications", os.path.expanduser("~/.local/share/flatpak/exports/share/applications")]
        for root in dirs:
            try:
                files = os.listdir(root)
            except OSError:
                continue
            for f in files:
                if not f.endswith(".desktop"):
                    continue
                try:
                    with open(os.path.join(root, f), encoding="utf-8", errors="replace") as fh:
                        txt = fh.read().split("\n[", 1)[0]  # [Desktop Entry] only, not the actions
                except OSError:
                    continue
                kv = dict(l.split("=", 1) for l in txt.splitlines() if "=" in l and not l.startswith("#"))
                if kv.get("NoDisplay", "").lower() == "true" or kv.get("Type", "Application") != "Application" or "Name" not in kv:
                    continue
                apps.setdefault(kv["Name"].lower(), {"name": kv["Name"], "target": f})
    return sorted(apps.values(), key=lambda a: a["name"].lower())


class Runner:
    """Runs scenes one at a time on a worker thread. The hooks are injected so the self-check can fake them."""

    def __init__(self, open_fn=open_target, media_fn=None, anc_fn=None, sleep=time.sleep, on_done=None):
        self._open, self._media, self._anc, self._sleep = open_fn, media_fn, anc_fn, sleep
        self._done = on_done or (lambda scene, log: None)
        self._lock = threading.Lock()  # one scene at a time; a second press while one runs waits its turn

    def run(self, scene):
        """Blocking. Returns the per-step log for the Test-run panel: [{type, value, ok, msg}]."""
        log = []
        with self._lock:
            for st in scene["steps"]:
                t, v, ok, msg = st["type"], st["value"], True, ""
                try:
                    if t in ("app", "url"):
                        if not v:
                            raise ValueError("nothing set")
                        if t == "url" and not url_ok(v):
                            raise ValueError("not an allowed link")
                        self._open(v, t == "url")
                    elif t == "delay":
                        self._sleep(float(v))
                    elif t == "media":
                        if not self._media:
                            raise RuntimeError("no media service here")
                        msg = self._media(v) or ""
                    elif t == "anc":
                        if not self._anc:
                            raise RuntimeError("buds not connected")
                        msg = self._anc(v) or ""
                except Exception as e:  # one broken step never stops the rest
                    ok, msg = False, str(e) or type(e).__name__
                log.append({"type": t, "value": v, "ok": ok, "msg": msg})
        try:
            self._done(scene, log)
        except Exception:
            pass
        return log

    def run_async(self, scene):
        threading.Thread(target=self.run, args=(scene,), daemon=True, name="scene").start()


if __name__ == "__main__":
    assert slug("Coding mood!") == "coding-mood" and slug("") == "scene"
    assert url_ok("https://x.y") and url_ok("spotify:playlist:abc") and url_ok("vscode://file/x")
    assert not url_ok("file:///C:/Windows/calc.exe") and not url_ok("JavaScript:alert(1)") and not url_ok(r"C:\x.exe") and not url_ok("nope")
    sc = clean_all([{"name": "Coding mood", "steps": [{"type": "url", "value": "file:///etc/passwd"}, {"type": "delay", "value": 999},
                                                      {"type": "media", "value": "rm -rf"}, {"type": "evil", "value": "x"}, "junk"]},
                    {"name": "Coding mood"}, None])
    assert [s["id"] for s in sc] == ["coding-mood", "coding-mood-2", "scene"], sc
    assert sc[0]["steps"] == [{"type": "url", "value": ""}, {"type": "delay", "value": 60.0}, {"type": "media", "value": "play"}]
    assert find(sc, "coding mood")["id"] == "coding-mood" and find(sc, "coding-mood-2")["id"] == "coding-mood-2" and not find(sc, "x")
    assert parse_argv(["--scene", "Coding mood"]) == ("Coding mood", None)
    assert parse_argv(["budsdesk://scene/coding%20mood/"]) == ("coding mood", None)
    assert parse_argv(["budsdesk://other/x", "04:5A:3D:04:78:A3"]) == (None, "04:5A:3D:04:78:A3")
    assert parse_argv(["--scene=Gaming"]) == ("Gaming", None) and parse_argv([]) == (None, None)
    opened, slept, done = [], [], []
    r = Runner(open_fn=lambda v, u: opened.append((v, u)), media_fn=lambda c: None, anc_fn=None, sleep=slept.append,
               on_done=lambda s, l: done.append(s["id"]))
    log = r.run(clean({"name": "t", "steps": [{"type": "app", "value": "code"}, {"type": "app", "value": ""}, {"type": "url", "value": "https://a.b"},
                                              {"type": "delay", "value": 2}, {"type": "media", "value": "play"}, {"type": "anc", "value": "high"}]}))
    assert [x["ok"] for x in log] == [True, False, True, True, True, False], log
    assert opened == [("code", False), ("https://a.b", True)] and slept == [2.0] and done == ["t"]
    assert all(clean(t)["steps"] for t in TEMPLATES)
    t0 = template(0, [{"name": "Visual Studio Code", "target": "C:/vsc.lnk"}, {"name": "Code::Blocks", "target": "x"}])
    assert t0["steps"][0] == {"type": "app", "value": "C:/vsc.lnk"} and "hint" in TEMPLATES[0]["steps"][0]
    apps = installed_apps()
    assert all({"name", "target"} <= set(a) for a in apps)
    print(f"ok; {len(apps)} installed apps found")
