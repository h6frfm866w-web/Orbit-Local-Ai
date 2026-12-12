"""Updates Nyvorra on this PC from a downloaded Nyvorra file. "Update Orbit.bat" runs this with Nyvorra's own Python.

It looks for the newest Nyvorra download in Downloads, Desktop and Documents (still zipped, or unzipped), checks
its signature with Nyvorra's own updater (app/updater.py), installs it, and opens Nyvorra again.
A file or folder dragged onto "Update Orbit.bat" is used instead of searching.
Nothing is deleted: the old files go into app/backup-<old version>."""
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
IS_WIN = os.name == "nt"


def say(t: str = "") -> None:
    print("  " + t, flush=True)


def load_updater():
    """Nyvorra's own updater, never one from a downloaded file (that file is what's being checked)."""
    path = APP / "updater.py"
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location("orbit_updater_local", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def installed_version() -> str:
    try:
        m = re.search(r'^VERSION = "([^"]+)"', (APP / "server.py").read_text(encoding="utf-8"), re.M)
        return m.group(1) if m else "0"
    except OSError:
        return "0"


def places() -> list[Path]:
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    out = [ROOT.parent]
    for base in (home, home / "OneDrive"):
        for name in ("Downloads", "Desktop", "Documents"):
            out.append(base / name)
    if os.environ.get("ORBIT_UPDATE_SEARCH"):            # testing: search these folders instead
        out = [Path(p) for p in os.environ["ORBIT_UPDATE_SEARCH"].split(os.pathsep)]
    seen, keep = set(), []
    for p in out:
        try:
            r = p.resolve()
        except OSError:
            continue
        if r not in seen and r.is_dir():
            seen.add(r)
            keep.append(r)
    return keep


def inside_orbit(p: Path) -> bool:
    try:
        p.resolve().relative_to(ROOT)
        return True
    except ValueError:
        return False


def candidates(folder: Path) -> list[Path]:
    """Nyvorra zips and unzipped Nyvorra folders in a folder, and one folder deeper inside folders named Nyvorra..."""
    found = []
    try:
        entries = list(folder.iterdir())
    except OSError:
        return found
    for e in entries:
        if "orbit" not in e.name.lower() or inside_orbit(e):
            continue
        try:
            if e.is_file() and e.suffix.lower() == ".zip":
                found.append(e)
            elif e.is_dir():
                found.append(e)
                for sub in e.iterdir():
                    if inside_orbit(sub):
                        continue
                    if (sub.is_file() and sub.suffix.lower() == ".zip" and "orbit" in sub.name.lower()) or \
                            (sub.is_dir() and (sub / "orbit-update.json").exists()):
                        found.append(sub)
        except OSError:
            continue
    return found


def read_any(up, path: Path) -> tuple[list[tuple[dict, dict, bytes]], str]:
    """Signed Nyvorra updates in a zip, a zip inside it, or an unzipped folder. Returns (updates, why it failed)."""
    blobs: list[bytes] = []
    if path.is_dir():
        if not (path / up.MANIFEST).exists():
            return [], ""
        tmp = Path(tempfile.mkdtemp(prefix="orbit-pack-")) / "update.zip"
        if not up.pack_folder(path, tmp):
            return [], "some of its files are missing or changed (unzip the download again)"
        blobs.append(tmp.read_bytes())
    else:
        try:
            if path.stat().st_size > up.MAX_SIZE:
                return [], ""
            data = path.read_bytes()
            z = zipfile.ZipFile(io.BytesIO(data))
            names = z.namelist()
        except (OSError, zipfile.BadZipFile):
            return [], ""
        if up.MANIFEST in names:
            blobs.append(data)
        else:                                    # the old "Nyvorra PC update" zips carry the update inside
            for n in names:
                info = z.getinfo(n)
                if n.lower().endswith(".zip") and info.file_size <= up.MAX_SIZE and len(blobs) < 3:
                    blobs.append(z.read(n))
    out, why = [], ""
    for b in blobs:
        try:
            man, files = up.read_package(b)
            out.append((man, files, b))
        except up.UpdateError as e:
            try:
                looks = up.MANIFEST in zipfile.ZipFile(io.BytesIO(b)).namelist()
            except zipfile.BadZipFile:
                looks = False
            if looks or path.is_dir():
                why = str(e)
    return out, why


def missing_libraries() -> list[str]:
    """Libraries in requirements.txt that aren't installed at that version in Nyvorra's Python."""
    from importlib import metadata
    out = []
    try:
        lines = (APP / "requirements.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        m = re.match(r"^\s*([A-Za-z0-9_.\-]+)\s*==\s*([^\s;#]+)", line)
        if not m:
            continue
        name, want = m.groups()
        have = None
        for n in (name, name.replace("-", "_"), name.replace("_", "-")):
            try:
                have = metadata.version(n)
                break
            except metadata.PackageNotFoundError:
                continue
        if have != want:
            out.append(name)
    return out


def install_libraries(up) -> None:
    need = missing_libraries()
    if not need:
        return
    say("Installing the libraries Nyvorra needs: " + ", ".join(need))
    say("(a minute or two, needs the internet) ...")
    good, log = up.install_requirements(ROOT, sys.executable)
    if good and not missing_libraries():
        say("Libraries installed.")
    else:
        say("Some libraries didn't install, so a few parts (like videos) may not work yet.")
        say("Double-click Update Nyvorra again later to try once more. What it said:")
        print(log[-600:])


def orbit_running() -> int:
    """The port of a Nyvorra running on this PC, or 0."""
    ports = list(range(7860, 7880))
    if os.environ.get("ORBIT_UPDATE_PORTS"):              # testing
        ports = [int(x) for x in os.environ["ORBIT_UPDATE_PORTS"].split(",") if x]
        return next((p for p in ports if _is_orbit(p)), 0)
    try:
        p = int(json.loads((APP / "data" / "config.json").read_text(encoding="utf-8")).get("port") or 7860)
        ports = sorted(set(ports) | set(range(p, p + 20)))
    except Exception:
        pass
    return next((p for p in ports if _is_orbit(p)), 0)


def _is_orbit(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.6) as r:
            return "ollama" in json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return False


def main() -> int:
    up = load_updater()
    if up is None:
        say("This Nyvorra is too old for this updater (app\\updater.py is missing).")
        return 1
    old = installed_version()
    say(f"Nyvorra in this folder: version {old}")
    say(f"({ROOT})")
    say()

    dragged = [Path(a.strip('"')) for a in sys.argv[1:] if a.strip('"')]
    if dragged:
        look = [p for p in dragged if p.exists()]
        say("Checking the file you dropped on the updater ...")
    else:
        look = [c for folder in places() for c in candidates(folder)]
        say("Looking for Nyvorra downloads in Downloads, Desktop and Documents ...")
    best, bad = None, []
    for path in look:
        found, why = read_any(up, path)
        if why:
            bad.append((path, why))
        for man, files, data in found:
            v = str(man.get("version") or "0")
            if best is None or up.newer(v, best[0]):
                best = (v, man, files, data, path)

    for path, why in bad:
        say(f"Skipped {path.name}: {why}")
    if best is None:
        say()
        say("No Nyvorra update file found.")
        say("Download the newest Nyvorra zip (from the email) into your Downloads folder,")
        say("then double-click Update Nyvorra again. You don't need to unzip it.")
        return 1
    new, man, files, data, src = best
    say(f"Found Nyvorra {new} in {src}")
    if not up.newer(new, old):
        if new == old and up.current_package(ROOT, old) is None:
            up.save_package(ROOT, data)          # lets the other Orbits on the Wi-Fi get this version
        say()
        say(f"Nyvorra is already up to date ({old}).")
        install_libraries(up)
        return 0

    port = orbit_running()
    if port:
        say()
        say("Nyvorra is open right now. Close the black Nyvorra window to go on")
        say("(the update waits here until it's closed).")
        while orbit_running():
            time.sleep(1.5)
        time.sleep(1.5)
        say("Nyvorra is closed.")

    say()
    say(f"Updating Nyvorra {old} to {new}.")
    say("Checking that the new version starts (this takes a few seconds) ...")
    ok, out = up.test_start(ROOT, files, sys.executable)
    if not ok:
        say("The new version didn't start in the test, so nothing was changed. What it said:")
        print(out[-1200:])
        return 1
    try:
        res = up.apply(ROOT, man, files, old)
    except up.UpdateError as e:
        say(str(e))
        return 1
    up.save_package(ROOT, data)
    say(f"Done: {len(res['changed'])} files updated. The old ones are in app\\backup-{old}.")
    install_libraries(up)
    say()
    say(f"Nyvorra {new} is ready.")
    if IS_WIN and not os.environ.get("ORBIT_UPDATE_NO_OPEN"):
        try:
            os.startfile(str(ROOT / "Start Orbit.bat"))
            say("Opening Nyvorra in a new window. You can close this one.")
        except OSError:
            say("Open Nyvorra from the desktop shortcut or Start Orbit.bat.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        say("Stopped. Nothing more was changed.")
        sys.exit(1)
