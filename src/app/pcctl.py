"""
Nyvorra PC control (Alpha and up): a short, fixed list of things Nyvorra can do on this Windows PC for you,
from the PC itself or (if you turn it on) from your phone with a PIN.

Rules this file keeps:
  - Only the actions in CATALOG ever run. The AI can SUGGEST one by its id (and a web address or a clipboard text);
    it can never write a command of its own, and nothing it suggests runs until the person presses the button.
  - Nothing here types for you, clicks for you, ends programs, deletes anything, installs anything, or changes a setting.
    The "Open" actions only open a folder, a page of Windows Settings, a website or a program that is already in
    your Start menu.
  - Restart and Shut down wait 30 seconds and can be cancelled (here or by the "Cancel" button).
  - From a phone: off until the person turns it on at the PC, and every action needs the PIN.
    Five wrong PINs lock the phone out for 5 minutes. The PIN is only ever stored as a salted hash.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import subprocess
import threading
import time
from pathlib import Path

IS_WIN = os.name == "nt"
FAKE = os.environ.get("ORBIT_FAKE_CTL") == "1"          # testing only: nothing really happens, actions are just logged
NO_WINDOW = 0x08000000 if IS_WIN else 0
COUNTDOWN = 30
RISK_NAMES = {0: "Safe", 1: "Check first", 2: "Asks to confirm"}

FOLDERS = {"downloads": "Downloads", "documents": "Documents", "desktop": "Desktop", "pictures": "Pictures",
           "music": "Music", "videos": "Videos"}

# id -> (group, title, what it does, risk). "key:" actions press one media key.
CATALOG = {
    "vol_up": ("Sound", "Volume up", "Turns the PC volume up a little (like pressing the volume key).", 0),
    "vol_down": ("Sound", "Volume down", "Turns the PC volume down a little.", 0),
    "mute": ("Sound", "Mute / unmute", "Switches the PC sound off or back on.", 0),
    "media_play": ("Sound", "Play / pause", "Plays or pauses whatever music or video is playing (the media key).", 0),
    "media_next": ("Sound", "Next track", "Skips to the next song or video.", 0),
    "media_prev": ("Sound", "Previous track", "Goes back to the last song or video.", 0),
    "screenshot": ("Screen", "Take a screenshot", "Takes a picture of everything on your screen and shows it here. "
                   "It only appears in Nyvorra and is saved in the Nyvorra folder.", 1),
    "screen_off": ("Screen", "Turn the screens off", "Switches the monitors off to save power. Move the mouse to wake them. "
                   "The PC keeps running.", 0),
    "lock": ("Power", "Lock the PC", "Locks Windows. Your programs keep running. You sign back in with your password.", 1),
    "sleep": ("Power", "Sleep", "Puts the PC to sleep. Unsaved work in a program that crashes on wake-up could be lost.", 2),
    "restart": ("Power", "Restart", f"Restarts the PC in {COUNTDOWN} seconds. Save your work first. You can cancel until then.", 2),
    "shutdown": ("Power", "Shut down", f"Turns the PC off in {COUNTDOWN} seconds. Save your work first. You can cancel until then. "
                 "From a phone you can't turn it back on again.", 2),
    "cancel_power": ("Power", "Cancel restart / shut down", "Stops a restart or shut down that was counting down.", 0),
    "open_url": ("Open", "Open a website", "Opens a web address (http or https only) in your normal browser.", 1),
    "clipboard": ("Open", "Send text to the PC clipboard", "Puts the text you type into the PC's clipboard so you can paste it "
                  "there. Nothing else happens.", 0),
}
for _k, _n in FOLDERS.items():
    CATALOG["folder:" + _k] = ("Open", f"Open {_n}", f"Opens your {_n} folder on the PC.", 0)

_MEDIA_KEYS = {"vol_up": 0xAF, "vol_down": 0xAE, "mute": 0xAD, "media_play": 0xB3, "media_next": 0xB0, "media_prev": 0xB1}
_URL = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.I)


# ------------------------------------------------------------------------------------------ the PIN
def _hash(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 120_000).hex()


def set_pin(settings: dict, pin: str) -> bool:
    pin = str(pin or "").strip()
    if not re.fullmatch(r"\d{4,8}", pin):
        return False
    salt = secrets.token_hex(8)
    settings["ctl_pin"] = {"salt": salt, "hash": _hash(pin, salt)}
    return True


def pin_set(settings: dict) -> bool:
    p = settings.get("ctl_pin")
    return bool(p and p.get("hash") and p.get("salt"))


_FAILS: dict[str, list] = {}          # who -> [count, locked_until]
_FAIL_LOCK = threading.Lock()


def check_pin(settings: dict, pin: str, who: str) -> tuple[bool, str]:
    """(ok, message). Wrong PINs are counted per phone address."""
    with _FAIL_LOCK:
        f = _FAILS.setdefault(who, [0, 0.0])
        if f[1] > time.time():
            return False, f"Too many wrong PINs. Try again in {int(f[1] - time.time()) // 60 + 1} minutes."
        if not pin_set(settings):
            return False, "Set a PIN on the PC first (Settings, PC control)."
        if not str(pin or "").strip():                       # just asking for the PIN box: not a wrong try
            return False, "Enter your PIN."
        p = settings["ctl_pin"]
        ok = secrets.compare_digest(_hash(str(pin or "").strip(), p["salt"]), p["hash"])
        if ok:
            f[0] = 0
            return True, ""
        f[0] += 1
        if f[0] >= 5:
            f[0], f[1] = 0, time.time() + 300
            return False, "Too many wrong PINs. Locked for 5 minutes."
        return False, f"Wrong PIN ({5 - f[0]} {'try' if 5 - f[0] == 1 else 'tries'} left)."


# ------------------------------------------------------------------------------------------ the list
def valid(action: str) -> bool:
    return action in CATALOG


def _icon(group: str) -> str:
    return {"Sound": "speaker", "Screen": "image", "Power": "power", "Open": "globe"}.get(group, "pulse")


def catalog(settings_pages: dict | None = None, with_apps: bool = True) -> list[dict]:
    """The groups shown on the page: [{name, items:[{id,title,does,risk,arg}]}]."""
    groups: dict[str, list] = {}
    for aid, (g, title, does, risk) in CATALOG.items():
        groups.setdefault(g, []).append({"id": aid, "title": title, "does": does, "risk": risk,
                                         "arg": "url" if aid == "open_url" else "text" if aid == "clipboard" else ""})
    for key, (_uri, name) in (settings_pages or {}).items():
        groups.setdefault("Windows Settings", []).append(
            {"id": "settings:" + key, "title": name, "does": f"Opens the \"{name}\" page of Windows Settings. "
             "It doesn't change anything.", "risk": 0, "arg": ""})
    if with_apps:
        for a in apps():
            groups.setdefault("Programs", []).append(
                {"id": "app:" + a["id"], "title": a["name"], "does": f"Opens {a['name']} from your Start menu.",
                 "risk": 0, "arg": ""})
    order = ["Sound", "Screen", "Power", "Open", "Windows Settings", "Programs"]
    return [{"name": g, "icon": _icon(g), "items": groups[g]} for g in order if g in groups]


_apps_cache: dict = {"t": 0.0, "v": []}
_SKIP = re.compile(r"uninstall|readme|read me|help|documentation|manual|license|release notes|website|support|"
                   r"remove|setup|installer|repair|updater|\bupdate\b", re.I)


def start_menu_dirs() -> list[Path]:
    out = []
    for env in ("PROGRAMDATA", "APPDATA"):
        base = os.environ.get(env)
        if base:
            out.append(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return out


def apps() -> list[dict]:
    """Programs from the Start menu, so Nyvorra can open them by name. 5 minute cache."""
    if time.time() - _apps_cache["t"] < 300:
        return _apps_cache["v"]
    seen, out = set(), []
    if FAKE and not IS_WIN:
        out = [{"id": hashlib.sha1(n.encode()).hexdigest()[:8], "name": n, "path": "/fake/" + n}
               for n in ("Notepad", "Calculator", "Steam", "Discord")]
    else:
        for d in start_menu_dirs():
            try:
                for p in d.rglob("*.lnk"):
                    name = p.stem.strip()
                    if not name or _SKIP.search(name) or name.lower() in seen:
                        continue
                    seen.add(name.lower())
                    out.append({"id": hashlib.sha1(str(p).lower().encode()).hexdigest()[:8], "name": name, "path": str(p)})
            except Exception:
                continue
    out.sort(key=lambda a: a["name"].lower())
    _apps_cache.update(t=time.time(), v=out[:300])
    return _apps_cache["v"]


def describe(action: str, arg: str = "", pages: dict | None = None) -> dict | None:
    """Title, what-it-does and risk for any valid action id (including settings: and app: ones)."""
    if action in CATALOG:
        g, title, does, risk = CATALOG[action]
        if arg and action == "open_url":
            does = f"Opens {arg} in your browser."
        return {"id": action, "title": title, "does": does, "risk": risk, "arg": arg}
    if action.startswith("settings:") and action[9:] in (pages or {}):
        n = (pages or {})[action[9:]][1]
        return {"id": action, "title": f"Open {n}", "does": f"Opens the \"{n}\" page of Windows Settings.", "risk": 0, "arg": ""}
    if action.startswith("app:"):
        a = next((x for x in apps() if x["id"] == action[4:]), None)
        if a:
            return {"id": action, "title": f"Open {a['name']}", "does": f"Opens {a['name']} from your Start menu.", "risk": 0,
                    "arg": ""}
    return None


# ------------------------------------------------------------------------------------------ doing it
_pending: dict = {"kind": "", "at": 0.0}
LOG_MAX = 80


def pending() -> dict | None:
    if _pending["kind"] and _pending["at"] > time.time():
        return {"kind": _pending["kind"], "seconds": int(_pending["at"] - time.time())}
    _pending.update(kind="", at=0.0)
    return None


def log(path: Path, entry: dict) -> None:
    try:
        rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except Exception:
        rows = []
    rows.append(entry)
    path.write_text(json.dumps(rows[-LOG_MAX:], ensure_ascii=False), encoding="utf-8")


def read_log(path: Path) -> list:
    try:
        return list(reversed(json.loads(path.read_text(encoding="utf-8"))))[:30]
    except Exception:
        return []


def _press(vk: int) -> None:
    import ctypes
    u = ctypes.windll.user32
    u.keybd_event(vk, 0, 0, 0)
    u.keybd_event(vk, 0, 2, 0)


def _screenshot(folder: Path) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    name = f"screen-{int(time.time())}-{secrets.token_hex(3)}.png"
    if FAKE and not IS_WIN:
        from PIL import Image
        Image.new("RGB", (640, 360), (20, 24, 40)).save(folder / name)
    else:
        from PIL import ImageGrab
        try:
            img = ImageGrab.grab(all_screens=True)
        except TypeError:
            img = ImageGrab.grab()
        img.save(folder / name)
    old = sorted(folder.glob("screen-*.png"), key=lambda p: p.stat().st_mtime)[:-5]      # keep the last 5 only
    for p in old:
        try:
            p.unlink()
        except OSError:
            pass
    return name


def run(action: str, arg: str, shots: Path, pages: dict, lock_fn) -> dict:
    """Does one action. Returns {ok, message, [shot], [pending]}. The caller has already checked who may do this."""
    info = describe(action, arg, pages)
    if not info:
        return {"ok": False, "message": "That isn't something Nyvorra can do."}
    if not (IS_WIN or FAKE):
        return {"ok": False, "message": "PC control works on Windows PCs for now."}
    arg = str(arg or "")
    try:
        if action == "cancel_power":
            if not FAKE:
                subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=NO_WINDOW, timeout=10)
            _pending.update(kind="", at=0.0)
            return {"ok": True, "message": "Cancelled. The PC will stay on."}
        if action in ("restart", "shutdown"):
            if not FAKE:
                flag = "/r" if action == "restart" else "/s"
                subprocess.run(["shutdown", flag, "/t", str(COUNTDOWN), "/c",
                                f"Nyvorra: {'restarting' if action == 'restart' else 'shutting down'} in {COUNTDOWN} "
                                "seconds. Open Nyvorra and press Cancel to stop it."],
                               capture_output=True, creationflags=NO_WINDOW, timeout=10)
            _pending.update(kind=action, at=time.time() + COUNTDOWN)
            return {"ok": True, "message": f"{'Restarting' if action == 'restart' else 'Shutting down'} in {COUNTDOWN} seconds. "
                                           "Press Cancel to stop it.", "pending": pending()}
        if action in _MEDIA_KEYS:
            if not FAKE:
                _press(_MEDIA_KEYS[action])
            return {"ok": True, "message": info["title"] + ": done."}
        if action == "screenshot":
            return {"ok": True, "message": "Here's your screen.", "shot": _screenshot(shots)}
        if action == "screen_off":
            if not FAKE:
                import ctypes
                ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)
            return {"ok": True, "message": "Screens off. Move the mouse to wake them."}
        if action == "lock":
            if FAKE:
                return {"ok": True, "message": "(test) PC locked."}
            ok, msg = lock_fn()
            return {"ok": ok, "message": msg}
        if action == "sleep":
            if not FAKE:
                subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=NO_WINDOW)
            return {"ok": True, "message": "Going to sleep."}
        if action == "open_url":
            u = arg.strip()
            parts = u.split("/")
            host = parts[2] if len(parts) > 2 else ""
            if not _URL.match(u) or len(u) > 500 or not host or "@" in host:      # no user:password@ tricks
                return {"ok": False, "message": "That isn't a web address Nyvorra can open (it must start with http:// or https://)."}
            if not FAKE:
                import webbrowser
                webbrowser.open(u)
            return {"ok": True, "message": "Opened in your browser."}
        if action == "clipboard":
            text = arg[:2000]
            if not text.strip():
                return {"ok": False, "message": "Type the text first."}
            if not FAKE:
                subprocess.run(["clip"], input=("\ufeff" + text).encode("utf-16-le"), creationflags=NO_WINDOW, timeout=10)
            return {"ok": True, "message": "Copied to the PC clipboard. Paste it there with Ctrl+V."}
        if action.startswith("folder:"):
            key = action[7:]
            target = Path.home() / FOLDERS[key]
            if not FAKE:
                os.startfile(str(target))      # type: ignore[attr-defined]
            return {"ok": True, "message": f"Opened {FOLDERS[key]}."}
        if action.startswith("settings:"):
            if not FAKE:
                os.startfile(pages[action[9:]][0])  # type: ignore[attr-defined]
            return {"ok": True, "message": f"Opened {pages[action[9:]][1]}."}
        if action.startswith("app:"):
            a = next(x for x in apps() if x["id"] == action[4:])
            if not FAKE:
                os.startfile(a["path"])         # type: ignore[attr-defined]
            return {"ok": True, "message": f"Opening {a['name']}."}
    except Exception as e:
        return {"ok": False, "message": f"That didn't work ({type(e).__name__}). Nothing was changed."}
    return {"ok": False, "message": "That isn't something Nyvorra can do."}


# ------------------------------------------------------------------------------------------ "tell it what to do"
def ask_prompt(pages: dict) -> str:
    lines = []
    for aid, (g, title, _does, _risk) in CATALOG.items():
        lines.append(f"{aid}: {title}")
    for k, (_u, n) in pages.items():
        lines.append(f"settings:{k}: Open {n} in Windows Settings")
    for a in apps()[:80]:
        lines.append(f"app:{a['id']}: Open {a['name']}")
    return ("You pick which button on a PC remote control the person means. Answer ONLY with JSON: "
            '{"action":"<id from the list>","arg":"<web address or text, only for open_url or clipboard, else empty>"}. '
            'If nothing in the list fits, answer {"action":"none","arg":""}. Never invent ids.\n\nThe buttons:\n' + "\n".join(lines))


def parse_ask(text: str) -> tuple[str, str]:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    try:
        m = re.search(r"\{.*\}", text, re.S)
        d = json.loads(m.group(0)) if m else {}
        return str(d.get("action") or "none").strip(), str(d.get("arg") or "").strip()[:2000]
    except Exception:
        return "none", ""


# Plain-words matching, so "turn it up" works even when the AI engine isn't running. Same fixed list as above.
_WORDS = [
    (r"\b(cancel|stop|abort)\b.*\b(shut ?down|restart|reboot|power)\b", "cancel_power"),
    (r"\bscreen ?shot\b|\bwhat'?s on (my|the) screen\b|\bshow me (my|the) screen\b", "screenshot"),
    (r"\b(turn|switch)\b.*\b(screens?|monitors?|display)\b.*\boff\b|\bscreens? off\b|\bmonitors? off\b", "screen_off"),
    (r"\bun ?mute\b|\bmute\b|\bsilence\b", "mute"),
    (r"\b(volume|sound)\b.*\b(up|louder|higher|raise|increase)\b|\blouder\b|\bturn (it|the volume) up\b", "vol_up"),
    (r"\b(volume|sound)\b.*\b(down|lower|quieter|softer|decrease)\b|\bquieter\b|\bturn (it|the volume) down\b", "vol_down"),
    (r"\b(next|skip)\b.*\b(song|track|video)?\b|\bskip\b", "media_next"),
    (r"\b(previous|last|go back)\b.*\b(song|track|video)\b", "media_prev"),
    (r"\b(pause|resume|play)\b.*\b(music|song|video|it|playing)?\b", "media_play"),
    (r"\block\b.*\b(pc|computer|screen|windows)\b|\block (it|up)\b", "lock"),
    (r"\bsleep\b", "sleep"),
    (r"\b(restart|reboot)\b", "restart"),
    (r"\b(shut ?down|power off|turn off)\b.*\b(pc|computer|it|down)\b|\bshut ?down\b", "shutdown"),
]


def keyword_match(text: str) -> tuple[str, str]:
    t = " ".join((text or "").lower().split())
    if not t:
        return "none", ""
    for pat, aid in _WORDS:
        if re.search(pat, t):
            return aid, ""
    for key in FOLDERS:
        if re.search(rf"\bopen\b.*\b{key}\b", t):
            return "folder:" + key, ""
    m = re.search(r"\b(?:open|go to|visit)\s+((?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?)", t)
    if m:
        u = m.group(1)
        return "open_url", u if u.startswith("http") else "https://" + u
    m = re.match(r"^(?:please\s+)?(?:open|start|launch|run)\s+(.+)$", t)
    if m:
        want = m.group(1).strip(" .!?")
        for a in apps():
            if a["name"].lower() == want or want in a["name"].lower():
                return "app:" + a["id"], ""
    return "none", ""
