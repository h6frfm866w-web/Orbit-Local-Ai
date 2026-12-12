"""
Nyvorra PC helper: finds common Windows problems and offers a short list of safe fixes.

Rules this file keeps:
  - Nyvorra only ever runs the fixes listed in fix_catalog(). The AI can suggest one by its id; it can never
    write a command of its own.
  - Every fix says exactly what it will do before it runs, and the person waits 5 seconds and then agrees.
    The wait is checked here too, so it can't be skipped.
  - Nothing here ends programs, opens Task Manager, edits the registry, changes a security setting, or deletes
    anything except old files in the person's own Temp folder. Most fixes just open the right page of
    Windows Settings.
"""
from __future__ import annotations

import json
import os
import platform
import secrets
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

IS_WIN = os.name == "nt"
FAKE = os.environ.get("ORBIT_FAKE_FIX") == "1"        # testing only: made-up scan results, nothing really opened
NO_WINDOW = 0x08000000 if IS_WIN else 0
WAIT_SECONDS = 5
TEMP_AGE_HOURS = 24

# Pages of Windows Settings that Nyvorra may open. Opening a page changes nothing by itself.
PAGES = {
    "storage": ("ms-settings:storagesense", "Storage"),
    "startup": ("ms-settings:startupapps", "Startup apps"),
    "update": ("ms-settings:windowsupdate", "Windows Update"),
    "drivers": ("ms-settings:windowsupdate-optionalupdates", "Optional updates (drivers)"),
    "apps": ("ms-settings:appsfeatures", "Installed apps"),
    "network": ("ms-settings:network-status", "Network and internet"),
    "sound": ("ms-settings:sound", "Sound"),
    "display": ("ms-settings:display", "Display"),
    "graphics": ("ms-settings:display-advancedgraphics", "Graphics"),
    "bluetooth": ("ms-settings:bluetooth", "Bluetooth and devices"),
    "printers": ("ms-settings:printers", "Printers and scanners"),
    "troubleshoot": ("ms-settings:troubleshoot", "Windows troubleshooters"),
    "defaults": ("ms-settings:defaultapps", "Default apps"),
    "mic": ("ms-settings:privacy-microphone", "Microphone privacy"),
    "camera": ("ms-settings:privacy-webcam", "Camera privacy"),
    "power": ("ms-settings:powersleep", "Power"),
    "gaming": ("ms-settings:gaming-gamemode", "Game Mode"),
    "security": ("windowsdefender:", "Windows Security"),
}


def available() -> bool:
    return IS_WIN or FAKE


def temp_dir() -> Path:
    return Path(os.environ.get("ORBIT_FIX_TEMP") or tempfile.gettempdir()).resolve()


def fix_catalog() -> dict:
    """Every fix Nyvorra can run: id -> {title, does}. Nothing outside this list ever runs."""
    out = {}
    for key, (_uri, name) in PAGES.items():
        out["open:" + key] = {
            "title": f"Open {name} in Windows Settings",
            "does": f"Nyvorra opens the \"{name}\" page of Windows Settings on this PC. It doesn't change any "
                    "setting. You decide what to press on that page.",
        }
    out["clean_temp"] = {
        "title": "Clear old temporary files",
        "does": f"Nyvorra deletes files that are more than {TEMP_AGE_HOURS} hours old from your own Temp folder "
                f"({temp_dir()}). These are leftovers that apps no longer need. Files that are in use are "
                "skipped. Nothing outside that folder is touched.",
    }
    out["flush_dns"] = {
        "title": "Clear the saved website addresses (DNS cache)",
        "does": "Nyvorra runs the Windows command \"ipconfig /flushdns\". It clears the list of website addresses "
                "Windows remembers, which fixes some \"can't reach this site\" problems. Nothing else changes.",
    }
    return out


def describe(fix_id: str) -> dict | None:
    f = fix_catalog().get(str(fix_id))
    return dict(f, id=fix_id) if f else None


# --------------------------------------------------------------------------------------
# The 5-second wait, checked on this side too
# --------------------------------------------------------------------------------------
_tickets: dict[str, dict] = {}
_lock = threading.Lock()


def prepare(fix_id: str, wait: int = WAIT_SECONDS) -> dict | None:
    """wait: seconds before the fix can run. Admin copies can use 0 (they still have to press Yes)."""
    f = describe(fix_id)
    if not f:
        return None
    now = time.time()
    with _lock:
        for k in [k for k, v in _tickets.items() if v["expires"] < now]:
            _tickets.pop(k, None)
        t = secrets.token_urlsafe(12)
        _tickets[t] = {"id": fix_id, "ready": now + wait, "expires": now + 300}
    return dict(f, ticket=t, wait=wait)


def run_ticket(ticket: str) -> dict:
    now = time.time()
    with _lock:
        t = _tickets.get(str(ticket))
        if not t or t["expires"] < now:
            return {"ok": False, "message": "That request ran out. Press the fix again."}
        if now < t["ready"] - 0.25:
            return {"ok": False, "message": "Wait for the timer to finish, then press the button."}
        _tickets.pop(str(ticket), None)
    res = run(t["id"])
    res["id"] = t["id"]
    res["title"] = (describe(t["id"]) or {}).get("title", t["id"])
    return res


# --------------------------------------------------------------------------------------
# The fixes themselves
# --------------------------------------------------------------------------------------
_fake_opened: list[str] = []


def run(fix_id: str) -> dict:
    """Runs one fix from the catalog. Anything else is refused."""
    if fix_id not in fix_catalog():
        return {"ok": False, "message": "Nyvorra doesn't have that fix."}
    try:
        if fix_id.startswith("open:"):
            uri, name = PAGES[fix_id[5:]]
            if FAKE:
                _fake_opened.append(uri)
            elif IS_WIN:
                os.startfile(uri)                      # the same as typing it into the Start menu
            else:
                return {"ok": False, "message": "This only works on a Windows PC."}
            return {"ok": True, "message": f"Opened {name} in Windows Settings."}
        if fix_id == "clean_temp":
            n, freed, skipped = clean_temp()
            return {"ok": True, "message": f"Deleted {n} old temporary file{'s' if n != 1 else ''} and freed "
                                           f"{freed / 1048576:.0f} MB. {skipped} in use were left alone."}
        if fix_id == "flush_dns":
            if FAKE:
                return {"ok": True, "message": "Cleared the saved website addresses."}
            if not IS_WIN:
                return {"ok": False, "message": "This only works on a Windows PC."}
            r = subprocess.run(["ipconfig", "/flushdns"], capture_output=True, text=True, timeout=20,
                               creationflags=NO_WINDOW)
            if r.returncode != 0:
                return {"ok": False, "message": "Windows couldn't clear them: " + (r.stdout or r.stderr or "").strip()[:200]}
            return {"ok": True, "message": "Cleared the saved website addresses."}
    except Exception as e:
        return {"ok": False, "message": f"That didn't work: {type(e).__name__}: {e}"}
    return {"ok": False, "message": "Nyvorra doesn't have that fix."}


def _temp_ok(d: Path) -> bool:
    """Only ever a real Temp folder: never a drive, the home folder, or Windows itself."""
    try:
        home = Path.home().resolve()
    except Exception:
        home = None
    name = d.name.lower()
    if len(d.parts) < 3 or d == home or not d.is_dir():
        return False
    if not ("temp" in name or "tmp" in name):
        return False
    low = str(d).lower().replace("/", "\\")
    return not any(bad in low for bad in ("\\windows\\system32", "\\program files", "\\windows\\winsxs"))


def temp_size() -> tuple[int, int]:
    """(old files, their bytes) in the Temp folder: what clean_temp would delete."""
    d = temp_dir()
    if not _temp_ok(d):
        return 0, 0
    cutoff, n, size = time.time() - TEMP_AGE_HOURS * 3600, 0, 0
    for root, _dirs, files in os.walk(d, followlinks=False):
        for f in files:
            try:
                st = os.lstat(os.path.join(root, f))
                if st.st_mtime < cutoff:
                    n += 1
                    size += st.st_size
            except OSError:
                pass
        if n > 200000:
            break
    return n, size


def clean_temp() -> tuple[int, int, int]:
    d = temp_dir()
    if not _temp_ok(d):
        raise RuntimeError("the Temp folder isn't where Nyvorra expects it, so nothing was deleted")
    cutoff, n, freed, skipped = time.time() - TEMP_AGE_HOURS * 3600, 0, 0, 0
    for root, dirs, files in os.walk(d, topdown=False, followlinks=False):
        for f in files:
            p = os.path.join(root, f)
            try:
                st = os.lstat(p)
                if st.st_mtime >= cutoff:
                    continue
                os.unlink(p)
                n += 1
                freed += st.st_size
            except OSError:
                skipped += 1                             # in use, or not ours to delete
        for sub in dirs:
            p = os.path.join(root, sub)
            try:
                if not os.path.islink(p) and os.lstat(p).st_mtime < cutoff:
                    os.rmdir(p)                          # only if it's empty now
            except OSError:
                pass
    return n, freed, skipped


# --------------------------------------------------------------------------------------
# Looking at the PC (read-only)
# --------------------------------------------------------------------------------------
def _ps(script: str, timeout: int = 30) -> str:
    """Runs a fixed, read-only PowerShell question and returns what it printed."""
    if not IS_WIN:
        return ""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=timeout,
                           creationflags=NO_WINDOW)
        return r.stdout or ""
    except Exception:
        return ""


def _json(text: str):
    try:
        d = json.loads(text.strip() or "null")
    except Exception:
        return []
    if d is None:
        return []
    return d if isinstance(d, list) else [d]


_apps_cache = {"t": 0.0, "v": []}
_FAKE_APPS = ["Blender", "Discord", "Google Chrome", "Microsoft Edge", "Minecraft Launcher", "NVIDIA App",
              "OBS Studio", "Roblox Player", "Roblox Studio", "Spotify", "Steam", "Visual Studio Code"]


def installed_apps(fresh: bool = False) -> list[str]:
    """Names of the apps installed on this PC, read from the list Windows itself keeps."""
    if FAKE:
        return list(_FAKE_APPS)
    if not IS_WIN:
        return []
    if not fresh and _apps_cache["v"] and time.time() - _apps_cache["t"] < 600:
        return _apps_cache["v"]
    names = set()
    try:
        import winreg
        roots = [(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                 (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                 (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")]
        for hive, path in roots:
            try:
                key = winreg.OpenKey(hive, path)
            except OSError:
                continue
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    sub = winreg.OpenKey(key, winreg.EnumKey(key, i))
                    name = str(winreg.QueryValueEx(sub, "DisplayName")[0]).strip()
                    try:
                        if int(winreg.QueryValueEx(sub, "SystemComponent")[0]) == 1:
                            continue
                    except OSError:
                        pass
                except OSError:
                    continue
                low = name.lower()
                if not name or len(name) > 70 or low.startswith(("update for", "security update", "hotfix", "kb")):
                    continue
                if "redistributable" in low or "runtime" in low or low.startswith("microsoft .net"):
                    continue
                names.add(name)
    except Exception:
        pass
    # Apps from the Microsoft Store are listed separately
    for row in _json(_ps("Get-StartApps | Select-Object -ExpandProperty Name | ConvertTo-Json -Compress", 20)):
        if isinstance(row, str) and 1 < len(row) <= 70:
            names.add(row.strip())
    out = sorted(names, key=str.lower)[:600]
    _apps_cache.update(t=time.time(), v=out)
    return out


def _internet_ok() -> bool:
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        try:
            socket.create_connection((host, port), timeout=3).close()
            return True
        except OSError:
            continue
    return False


def _names_ok() -> bool:
    try:
        socket.getaddrinfo("www.microsoft.com", 443)
        return True
    except OSError:
        return False


def _fake_scan() -> dict:
    return {"findings": [
        {"id": "disk", "level": "fix", "title": "Drive C: is almost full", "detail": "11 GB free of 476 GB. Windows and games slow down or fail to update when a drive is this full.",
         "fixes": ["clean_temp", "open:storage"]},
        {"id": "crash", "level": "check", "title": "Roblox Studio crashed 4 times this week", "detail": "Repairing or updating the app usually fixes repeat crashes. In Installed apps, press the three dots next to it, then Advanced options or Modify.",
         "fixes": ["open:apps", "open:drivers"]},
        {"id": "startup", "level": "check", "title": "14 apps start with Windows", "detail": "Each one makes the PC slower to start. Turn off the ones you don't need right away.",
         "fixes": ["open:startup"]}],
        "fine": ["The internet connection works.", "Windows Security is on.", "No devices are reporting a problem."],
        "facts": facts()}


def facts() -> dict:
    out = {"windows": platform.platform() if IS_WIN else "Windows 11 (test)", "machine": platform.machine()}
    try:
        import psutil
        vm = psutil.virtual_memory()
        out["memory_gb"] = round(vm.total / 1024 ** 3, 1)
        out["memory_used_pct"] = round(vm.percent)
        out["days_on"] = round((time.time() - psutil.boot_time()) / 86400, 1)
    except Exception:
        pass
    return out


def scan() -> dict:
    """Looks for common problems. Reads only; changes nothing."""
    if FAKE:
        time.sleep(0.6)
        return _fake_scan()
    if not IS_WIN:
        return {"findings": [], "fine": [], "facts": facts()}
    findings, fine = [], []
    f = facts()

    # 1. Drive space
    try:
        import psutil
        low = []
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in part.opts or not part.fstype:
                continue
            try:
                u = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue
            free_gb, total_gb = u.free / 1024 ** 3, u.total / 1024 ** 3
            if total_gb > 8 and (free_gb < 15 or u.percent > 92):
                low.append(f"{part.device.rstrip(chr(92))} has {free_gb:.0f} GB free of {total_gb:.0f} GB")
        if low:
            findings.append({"id": "disk", "level": "fix", "title": "A drive is almost full",
                             "detail": "; ".join(low) + ". Windows and games slow down or fail to update when a "
                                       "drive is this full.", "fixes": ["clean_temp", "open:storage"]})
        else:
            fine.append("Your drives have enough free space.")
    except Exception:
        pass

    # 2. Old temporary files
    try:
        n, size = temp_size()
        if size > 500 * 1048576:
            findings.append({"id": "temp", "level": "fix", "title": f"{size / 1024 ** 3:.1f} GB of old temporary files",
                             "detail": f"{n} leftover files in your Temp folder that apps no longer need.",
                             "fixes": ["clean_temp"]})
    except Exception:
        pass

    # 3. Memory
    if f.get("memory_used_pct", 0) >= 90:
        findings.append({"id": "memory", "level": "check", "title": f"Memory is {f['memory_used_pct']}% full right now",
                         "detail": "Close apps and browser tabs you aren't using. If it's always this full, fewer apps "
                                   "starting with Windows helps.", "fixes": ["open:startup"]})

    # 4. Time since the last restart
    if f.get("days_on", 0) >= 7:
        findings.append({"id": "restart", "level": "check", "title": f"This PC hasn't restarted for {f['days_on']:.0f} days",
                         "detail": "A restart clears out a lot of small problems and lets updates finish. Save your "
                                   "work, then use Start, Power, Restart.", "fixes": ["open:update"]})

    # 5. Apps that start with Windows
    rows = _json(_ps("Get-CimInstance Win32_StartupCommand | Select-Object Name | ConvertTo-Json -Compress", 25))
    if len(rows) >= 10:
        findings.append({"id": "startup", "level": "check", "title": f"{len(rows)} apps start with Windows",
                         "detail": "Each one makes the PC slower to start. Turn off the ones you don't need right away.",
                         "fixes": ["open:startup"]})

    # 6. Devices reporting a problem
    rows = _json(_ps("Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'Error' } "
                     "| Select-Object -First 8 FriendlyName | ConvertTo-Json -Compress", 40))
    names = [str(r.get("FriendlyName")) for r in rows if isinstance(r, dict) and r.get("FriendlyName")]
    if names:
        findings.append({"id": "devices", "level": "fix", "title": f"{len(names)} device{'s' if len(names) != 1 else ''} reporting a problem",
                         "detail": ", ".join(names[:6]) + ". A missing or broken driver is the usual cause. Windows lists "
                                   "driver updates under Optional updates.", "fixes": ["open:drivers", "open:update"]})
    else:
        fine.append("No devices are reporting a problem.")

    # 7. Apps that crashed this week
    rows = _json(_ps("Get-WinEvent -FilterHashtable @{LogName='Application'; ProviderName='Application Error'; "
                     "StartTime=(Get-Date).AddDays(-7)} -MaxEvents 200 -ErrorAction SilentlyContinue | "
                     "ForEach-Object { $_.Properties[0].Value } | Group-Object | Sort-Object Count -Descending | "
                     "Select-Object -First 5 Name, Count | ConvertTo-Json -Compress", 45))
    for r in rows:
        if isinstance(r, dict) and r.get("Name") and int(r.get("Count") or 0) >= 2:
            app = str(r["Name"])[:60]
            findings.append({"id": "crash:" + app, "level": "check", "title": f"{app} crashed {int(r['Count'])} times this week",
                             "detail": "Repairing or updating the app usually fixes repeat crashes. In Installed apps, "
                                       "press the three dots next to it, then Advanced options or Modify. Games and "
                                       "3D apps also crash with old graphics drivers.",
                             "fixes": ["open:apps", "open:drivers"]})

    # 8. Internet
    if _internet_ok():
        if _names_ok():
            fine.append("The internet connection works.")
        else:
            findings.append({"id": "dns", "level": "fix", "title": "The internet is connected, but websites can't be found",
                             "detail": "Windows can't turn website names into addresses right now.",
                             "fixes": ["flush_dns", "open:network"]})
    else:
        findings.append({"id": "offline", "level": "fix", "title": "This PC isn't reaching the internet",
                         "detail": "Check the Wi-Fi or cable first. Restarting the router fixes this more often than "
                                   "anything on the PC.", "fixes": ["open:network", "flush_dns"]})

    # 9. Windows Security
    rows = _json(_ps("Get-MpComputerStatus -ErrorAction SilentlyContinue | Select-Object RealTimeProtectionEnabled, "
                     "AntivirusEnabled | ConvertTo-Json -Compress", 25))
    if rows and isinstance(rows[0], dict):
        if rows[0].get("RealTimeProtectionEnabled") is False and rows[0].get("AntivirusEnabled") is not False:
            findings.append({"id": "security", "level": "fix", "title": "Windows Security's real-time protection is off",
                             "detail": "That leaves the PC open to viruses. Turn it back on under Virus and threat "
                                       "protection, unless another antivirus is doing the job.", "fixes": ["open:security"]})
        elif rows[0].get("RealTimeProtectionEnabled"):
            fine.append("Windows Security is on.")

    return {"findings": findings, "fine": fine, "facts": f}


def with_fixes(result: dict) -> dict:
    """Adds each fix's title so the screen can show a button for it."""
    cat = fix_catalog()
    for item in result.get("findings", []):
        item["fixes"] = [{"id": i, "title": cat[i]["title"]} for i in item.get("fixes", []) if i in cat]
    return result


ASK_SYSTEM = """You are Nyvorra's Windows helper. Someone has a problem on their own Windows PC and you help them fix it.

About this PC: {facts}

How to answer:
- Start with the most likely cause in one sentence.
- Then numbered steps, the easiest and safest first, at most 7. One thing to do per step, with the exact names of the buttons and menus in Windows.
- Plain words. No long explanations.
- Never tell them to edit the registry, delete files in the Windows or Program Files folders, turn off antivirus or the firewall, or download "driver updater", "cleaner" or "optimizer" tools.
- If a step could lose their data, say so in that step. If it needs the app's maker or a repair shop, say so.

Nyvorra has these ready-made fixes it can do for them after they agree:
{fixes}
If one or more of these would really help with this problem, add one last line that starts with FIXES: followed by the ids, separated by commas (3 at most). If none fit, leave that line out."""


def ask_prompt(extra_facts: str = "") -> str:
    f = facts()
    bits = [f.get("windows", "Windows")]
    if f.get("memory_gb"):
        bits.append(f"{f['memory_gb']} GB of memory")
    if extra_facts:
        bits.append(extra_facts)
    fixes = "\n".join(f"- {k}: {v['title']}" for k, v in fix_catalog().items())
    return ASK_SYSTEM.format(facts=", ".join(bits), fixes=fixes)


def split_answer(text: str) -> tuple[str, list[dict]]:
    """The answer for the person, and the catalog fixes the AI picked (anything not in the catalog is dropped)."""
    cat, picked, keep = fix_catalog(), [], []
    for line in (text or "").splitlines():
        if line.strip().upper().startswith("FIXES:"):
            for part in line.split(":", 1)[1].replace(";", ",").split(","):
                fid = part.strip().strip("`*. ").lower()
                if fid in cat and fid not in [p["id"] for p in picked]:
                    picked.append({"id": fid, "title": cat[fid]["title"]})
        else:
            keep.append(line)
    return "\n".join(keep).strip(), picked[:3]
