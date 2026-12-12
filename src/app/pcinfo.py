"""
The task manager's computer side: usage numbers, open apps, ending apps, locking the computer.
Works on Windows and Mac. Uses psutil (installed automatically the first time if it's missing) and,
on Windows, nvidia-smi for the graphics card.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
NO_WINDOW = 0x08000000 if IS_WIN else 0

try:
    import psutil  # type: ignore
except Exception:  # pragma: no cover - depends on the PC
    psutil = None

_install = {"state": "idle", "error": ""}

# Never offered as "end task": Windows itself, and Nyvorra's own engine.
PROTECTED = {
    "system", "system idle process", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
    "services.exe", "lsass.exe", "lsaiso.exe", "svchost.exe", "fontdrvhost.exe", "dwm.exe", "memory compression",
    "secure system", "explorer.exe", "sihost.exe", "ctfmon.exe", "audiodg.exe", "spoolsv.exe", "conhost.exe",
    "ollama.exe", "ollama", "searchhost.exe", "startmenuexperiencehost.exe", "textinputhost.exe",
    "shellexperiencehost.exe", "runtimebroker.exe", "taskhostw.exe", "msmpeng.exe", "securityhealthservice.exe",
    "llama-server.exe", "llama-server",
    # Mac
    "kernel_task", "launchd", "windowserver", "loginwindow", "finder", "dock", "systemuiserver", "controlcenter",
    "notificationcenter", "coreaudiod", "mds", "mds_stores", "spotlight", "cfprefsd", "distnoted",
}


def ensure_psutil(root: Path) -> bool:
    """Imports psutil, installing it with Nyvorra's own uv the first time if needed."""
    global psutil
    if psutil is not None:
        return True
    if _install["state"] == "running":
        return False
    uv = root / "runtime" / "uv" / ("uv.exe" if IS_WIN else "uv")
    if not uv.exists():
        _install.update(state="failed", error="Nyvorra's installer tool (uv) is missing.")
        return False

    def work():
        _install["state"] = "running"
        try:
            r = subprocess.run([str(uv), "pip", "install", "--python", sys.executable, "psutil==7.1.0"],
                               capture_output=True, text=True, timeout=300, creationflags=NO_WINDOW)
            if r.returncode != 0:
                raise RuntimeError((r.stderr or r.stdout)[-300:])
            import importlib
            globals()["psutil"] = importlib.import_module("psutil")
            _install["state"] = "done"
        except Exception as e:
            _install.update(state="failed", error=str(e)[:300])
    threading.Thread(target=work, daemon=True).start()
    return False


# ---------------------------------------------------------------------------- graphics card
_gpu_cache = {"t": 0.0, "v": None}


def nvidia_smi() -> str | None:
    for c in (shutil.which("nvidia-smi"),
              os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "nvidia-smi.exe"),
              os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "NVIDIA Corporation", "NVSMI",
                           "nvidia-smi.exe")):
        if c and os.path.isfile(c):
            return c
    return None


def gpu_stats() -> dict | None:
    if time.time() - _gpu_cache["t"] < 1.5:
        return _gpu_cache["v"]
    exe = nvidia_smi()
    v = None
    if exe:
        try:
            out = subprocess.run([exe, "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,"
                                       "power.draw,fan.speed", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=5, creationflags=NO_WINDOW).stdout
            parts = [p.strip() for p in out.strip().splitlines()[0].split(",")]

            def num(x):
                try:
                    return float(x)
                except ValueError:
                    return None
            v = {"name": parts[0], "use": num(parts[1]), "mem_used": num(parts[2]), "mem_total": num(parts[3]),
                 "temp": num(parts[4]), "power": num(parts[5]), "fan": num(parts[6])}
        except Exception:
            v = None
    _gpu_cache.update(t=time.time(), v=v)
    return v


# ---------------------------------------------------------------------------- apps with windows
def mac_apps() -> dict[int, str]:
    """pid -> app name for the Mac apps the user opened (the ones in the Dock), without their helpers."""
    import re
    out: dict[int, str] = {}
    me = os.getuid() if hasattr(os, "getuid") else None
    for p in psutil.process_iter(["pid", "exe", "uids"]):
        try:
            exe = p.info["exe"] or ""
            if me is not None and p.info["uids"] and p.info["uids"].real != me:
                continue
            if exe.count(".app/") != 1 or exe.startswith(("/System/Library/", "/Library/", "/usr/")):
                continue
            m = re.search(r"/([^/]+)\.app/Contents/MacOS/[^/]+$", exe)
            if m and "/Library/" not in exe.split(".app/")[0]:
                out[int(p.info["pid"])] = m.group(1)
        except Exception:
            continue
    return out


def window_titles() -> dict[int, str]:
    """pid -> main window title, for apps that have a visible window."""
    if IS_MAC and psutil is not None:
        return mac_apps()
    if not IS_WIN:
        return {}
    import ctypes
    import ctypes.wintypes as wt
    user32 = ctypes.windll.user32
    try:
        dwm = ctypes.windll.dwmapi
    except Exception:
        dwm = None
    titles: dict[int, str] = {}
    proc_t = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

    def cb(hwnd, _lp):
        try:
            if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):   # 4 = GW_OWNER
                return True
            if dwm is not None:
                cloaked = ctypes.c_int(0)
                dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
                if cloaked.value:
                    return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if buf.value.strip() and buf.value not in ("Program Manager",):
                titles.setdefault(int(pid.value), buf.value)
        except Exception:
            pass
        return True
    user32.EnumWindows(proc_t(cb), 0)
    return titles


_procs: dict[int, object] = {}


def _proc(pid: int):
    p = _procs.get(pid)
    if p is None:
        p = psutil.Process(pid)
        p.cpu_percent(None)          # first call primes the counter
        _procs[pid] = p
    return p


def snapshot(protect_pids: set[int], drive: str) -> dict:
    if psutil is None:
        return {"ready": False, "installing": _install["state"], "error": _install["error"]}
    vm = psutil.virtual_memory()
    try:
        du = psutil.disk_usage(drive)
        disk = {"free": du.free, "total": du.total, "drive": drive}
    except Exception:
        disk = None
    titles = window_titles()
    ncpu = psutil.cpu_count() or 1
    apps, others = [], []
    alive = set()
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            pid = p.info["pid"]
            alive.add(pid)
            name = p.info["name"] or "?"
            mem = p.info["memory_info"].rss if p.info["memory_info"] else 0
            item = {"pid": pid, "name": name, "mem": mem,
                    "can_end": name.lower() not in PROTECTED and pid not in protect_pids and pid > 4}
            if pid in titles:
                item["title"] = titles[pid]
                try:
                    item["cpu"] = round(_proc(pid).cpu_percent(None) / ncpu, 1)
                except Exception:
                    item["cpu"] = 0.0
                apps.append(item)
            else:
                others.append(item)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    for pid in list(_procs):
        if pid not in alive:
            _procs.pop(pid, None)
    apps.sort(key=lambda x: -x["mem"])
    others.sort(key=lambda x: -x["mem"])
    bat = None
    try:
        b = psutil.sensors_battery()
        if b is not None:
            bat = {"percent": round(b.percent), "plugged": bool(b.power_plugged)}
    except Exception:
        pass
    return {
        "ready": True,
        "cpu": psutil.cpu_percent(None),
        "cores": ncpu,
        "ram": {"used": vm.total - vm.available, "total": vm.total, "percent": vm.percent},
        "gpu": gpu_stats(),
        "disk": disk,
        "battery": bat,
        "uptime": int(time.time() - psutil.boot_time()),
        "apps": apps[:25],
        "background": others[:12],
    }


def end_task(pid: int, protect_pids: set[int]) -> tuple[bool, str]:
    if psutil is None:
        return False, "The task manager is still getting ready."
    try:
        p = psutil.Process(pid)
        name = p.name()
        if name.lower() in PROTECTED or pid in protect_pids or pid <= 4:
            return False, f"{name} is part of {'Windows' if IS_WIN else 'the computer'} or Nyvorra, so it can't be closed from here."
        p.terminate()
        try:
            p.wait(timeout=4)
        except psutil.TimeoutExpired:
            p.kill()
        return True, f"Closed {name}."
    except psutil.NoSuchProcess:
        return True, "It was already closed."
    except psutil.AccessDenied:
        return False, "The computer didn't allow closing that one (it may need admin rights)."
    except Exception as e:
        return False, f"Couldn't close it: {e}"


def lock_pc() -> tuple[bool, str]:
    if IS_MAC:
        try:
            r = subprocess.run(["pmset", "displaysleepnow"], capture_output=True, timeout=10)
            return r.returncode == 0, ("Mac locked (screen off)." if r.returncode == 0 else "The Mac didn't lock.")
        except Exception as e:
            return False, f"Couldn't lock the Mac: {e}"
    if not IS_WIN:
        return False, "Locking only works on Windows and Mac."
    import ctypes
    ok = bool(ctypes.windll.user32.LockWorkStation())
    return ok, "PC locked." if ok else "Windows didn't lock the PC."
