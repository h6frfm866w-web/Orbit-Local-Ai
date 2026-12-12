"""
Nyvorra updates.

An update is a zip made by Nyvorra's author. It holds the new files, a list of them with their fingerprints
(orbit-update.json), and a signature of that list (orbit-update.sig). Nyvorra only installs an update when
the signature matches Nyvorra's update key below, so a changed or fake update file is refused.

Updates arrive three ways:
  - Settings, Updates, "Install an update file" (on the computer or from the phone),
  - automatically from another Nyvorra on the same Wi-Fi that already has a newer version,
  - the Mac installer, when it finds an older Nyvorra on the Mac.

Before anything is replaced, the new version is test-started in a temporary folder. The old files are kept
in app/backup-<old version>/.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

PUBLIC_KEY = bytes.fromhex("de33c699a8cd8134e20768a6bf68bf3f95007a25e3d97f59db4d2d34c53d4817")
MANIFEST = "orbit-update.json"
SIGNATURE = "orbit-update.sig"
MAX_SIZE = 60 * 1024 * 1024
IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
NO_WINDOW = 0x08000000 if IS_WIN else 0

# What an update may write. Nothing outside these (never app/data, the models or Python itself).
ALLOWED = re.compile(r"^(app/[A-Za-z0-9_\-]+\.py|app/requirements\.txt|app/ui/[A-Za-z0-9_\-.]+\.(html|mjs|png|ico|svg|css)"
                     r"|app/kit/[A-Za-z0-9_\-.]+\.luau|README\.txt|installer/README-Mac\.txt"
                     r"|Install Orbit\.command|Start Orbit\.command)$")


class UpdateError(Exception):
    """Something people can read: shown as is."""


# ------------------------------------------------------------------------------------------ Ed25519
# Signature check from RFC 8032 (the reference code), so no extra library is needed.
_p = 2 ** 255 - 19
_q = 2 ** 252 + 27742317777372353535851937790883648493


def _inv(x):
    return pow(x, _p - 2, _p)


_d = -121665 * _inv(121666) % _p
_sqrt_m1 = pow(2, (_p - 1) // 4, _p)


def _add(P, Q):
    A, B = (P[1] - P[0]) * (Q[1] - Q[0]) % _p, (P[1] + P[0]) * (Q[1] + Q[0]) % _p
    C, D = 2 * P[3] * Q[3] * _d % _p, 2 * P[2] * Q[2] % _p
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F, G * H, F * G, E * H)


def _mul(s, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        s >>= 1
    return Q


def _equal(P, Q):
    return (P[0] * Q[2] - Q[0] * P[2]) % _p == 0 and (P[1] * Q[2] - Q[1] * P[2]) % _p == 0


def _recover_x(y, sign):
    if y >= _p:
        return None
    x2 = (y * y - 1) * _inv(_d * y * y + 1)
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_p + 3) // 8, _p)
    if (x * x - x2) % _p != 0:
        x = x * _sqrt_m1 % _p
    if (x * x - x2) % _p != 0:
        return None
    if (x & 1) != sign:
        x = _p - x
    return x


_gy = 4 * _inv(5) % _p
_gx = _recover_x(_gy, 0)
_G = (_gx, _gy, 1, _gx * _gy % _p)


def _decompress(s: bytes):
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)
    return None if x is None else (x, y, 1, x * y % _p)


def ed25519_verify(public: bytes, msg: bytes, sig: bytes) -> bool:
    if len(public) != 32 or len(sig) != 64:
        return False
    A = _decompress(public)
    R = _decompress(sig[:32])
    if not A or not R:
        return False
    s = int.from_bytes(sig[32:], "little")
    if s >= _q:
        return False
    h = int.from_bytes(hashlib.sha512(sig[:32] + public + msg).digest(), "little") % _q
    return _equal(_mul(s, _G), _add(R, _mul(h, A)))


# ------------------------------------------------------------------------------------------ versions
def vtuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "0")[:4]) or (0,)


def newer(a: str, b: str) -> bool:
    """True when version a is newer than version b."""
    return vtuple(a) > vtuple(b)


# ------------------------------------------------------------------------------------------ reading
def read_package(data: bytes) -> tuple[dict, dict[str, bytes]]:
    """Checks an update file. Returns (manifest, {path: contents}) or raises UpdateError."""
    if len(data) > MAX_SIZE:
        raise UpdateError("That file is too big to be a Nyvorra update.")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = set(z.namelist())
    except zipfile.BadZipFile:
        raise UpdateError("That isn't a Nyvorra update file (it isn't a zip).")
    if MANIFEST not in names or SIGNATURE not in names:
        raise UpdateError("That isn't a Nyvorra update file. Use a Nyvorra update file (Orbit-<version>.zip), "
                          "not the full Nyvorra download.")
    raw = z.read(MANIFEST)
    try:
        sig = bytes.fromhex(z.read(SIGNATURE).decode("ascii").strip())
    except ValueError:
        sig = b""
    if not ed25519_verify(PUBLIC_KEY, raw, sig):
        raise UpdateError("This update file isn't signed with Nyvorra's update key, so it wasn't installed. "
                          "It may have been changed or damaged. Download it again.")
    man = json.loads(raw.decode("utf-8"))
    files: dict[str, bytes] = {}
    for path, info in (man.get("files") or {}).items():
        if not ALLOWED.match(path) or ".." in path:
            raise UpdateError(f"The update contains a file Nyvorra doesn't allow ({path}).")
        if path not in names:
            raise UpdateError(f"The update file is missing {path}. Download it again.")
        body = z.read(path)
        if hashlib.sha256(body).hexdigest() != info.get("sha256"):
            raise UpdateError(f"{path} in the update file is damaged. Download it again.")
        files[path] = body
    if not files or "app/server.py" not in files:
        raise UpdateError("The update file is empty.")
    return man, files


def target(root: Path, path: str) -> Path | None:
    """Where a packaged file goes on this computer (None = not used on this kind of computer)."""
    if path.endswith(".command"):
        return root / path if IS_MAC else None
    if path == "installer/README-Mac.txt":
        return root / "READ ME FIRST.txt" if IS_MAC else None
    if path == "README.txt":
        return None if IS_MAC else root / path
    return root / path


# ------------------------------------------------------------------------------------------ installing
def test_start(root: Path, files: dict[str, bytes], python: str) -> tuple[bool, str]:
    """Copies Nyvorra's code plus the new files into a temporary folder and checks the new version starts."""
    tmp = Path(tempfile.mkdtemp(prefix="orbit-update-"))
    try:
        app = root / "app"
        for src in list(app.glob("*.py")) + list((app / "ui").glob("*")) + list((app / "kit").glob("*")) + \
                [app / "requirements.txt"]:
            if src.is_file():
                dest = tmp / src.relative_to(root)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
        for path, body in files.items():
            if path.startswith("app/"):
                dest = tmp / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(body)
        env = dict(os.environ, ORBIT_CHECK="1", PYTHONUTF8="1")
        r = subprocess.run([python, str(tmp / "app" / "server.py"), "--check"], cwd=str(tmp), env=env,
                           capture_output=True, text=True, timeout=180, creationflags=NO_WINDOW)
        out = ((r.stdout or "") + (r.stderr or "")).strip()
        return r.returncode == 0 and "ORBIT-CHECK-OK" in out, out[-1500:]
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def apply(root: Path, man: dict, files: dict[str, bytes], old_version: str) -> dict:
    """Backs up the files that change, then writes the new ones. Returns what changed."""
    backup = root / "app" / f"backup-{old_version}"
    changed, req_changed = [], False
    done: list[tuple[Path, bytes | None]] = []        # (file, its old contents) for putting things back
    try:
        for path, body in files.items():
            dest = target(root, path)
            if dest is None:
                continue
            old = dest.read_bytes() if dest.exists() else None
            if old == body:
                continue
            if old is not None:
                b = backup / path
                b.parent.mkdir(parents=True, exist_ok=True)
                if not b.exists():
                    b.write_bytes(old)
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".new")
            tmp.write_bytes(body)
            os.replace(tmp, dest)
            done.append((dest, old))
            if dest.suffix == ".command":
                os.chmod(dest, 0o755)
            changed.append(path)
            if path == "app/requirements.txt":
                req_changed = True
    except Exception as e:
        for dest, old in reversed(done):          # half an update is worse than none: undo it
            try:
                if old is None:
                    dest.unlink()
                else:
                    dest.write_bytes(old)
            except OSError:
                pass
        raise UpdateError(f"Couldn't replace Nyvorra's files ({e}). Nothing was changed. Close other programs "
                          "that might be using the Nyvorra folder and try again.")
    return {"changed": changed, "requirements_changed": req_changed, "backup": str(backup)}


def install_requirements(root: Path, python: str) -> tuple[bool, str]:
    uv = root / "runtime" / "uv" / ("uv.exe" if IS_WIN else "uv")
    cmd = ([str(uv), "pip", "install", "--python", python, "-r", str(root / "app" / "requirements.txt")]
           if uv.exists() else [python, "-m", "pip", "install", "-r", str(root / "app" / "requirements.txt")])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, creationflags=NO_WINDOW)
        return r.returncode == 0, ((r.stdout or "") + (r.stderr or ""))[-800:]
    except Exception as e:
        return False, str(e)


def save_package(root: Path, data: bytes) -> Path:
    """Keeps the signed update of the version now installed, so other Orbits on the Wi-Fi can get it."""
    d = root / "app" / "update"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "current.zip"
    tmp = d / "current.zip.new"
    tmp.write_bytes(data)
    os.replace(tmp, p)
    return p


def pack_folder(folder: Path, out: Path) -> bool:
    """Rebuilds the signed update from an unzipped copy of it (the one-file download unzipped on a Mac), so
    this Nyvorra can pass its version on to the others. Only works when every file is still exactly as signed."""
    try:
        raw = (folder / MANIFEST).read_bytes()
        sig = (folder / SIGNATURE).read_bytes()
        man = json.loads(raw.decode("utf-8"))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(MANIFEST, raw)
            z.writestr(SIGNATURE, sig)
            for path in man.get("files") or {}:
                z.writestr(path, (folder / path).read_bytes())
        data = buf.getvalue()
        read_package(data)                     # signature and every fingerprint must match
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        return True
    except Exception:
        return False


def current_package(root: Path, version: str) -> bytes | None:
    """The signed update for the running version, if this Nyvorra has one."""
    p = root / "app" / "update" / "current.zip"
    try:
        data = p.read_bytes()
        man = json.loads(zipfile.ZipFile(io.BytesIO(data)).read(MANIFEST))
        return data if man.get("version") == version else None
    except Exception:
        return None


if __name__ == "__main__":                     # python updater.py --pack <unzipped update folder> <out.zip>
    if len(sys.argv) == 4 and sys.argv[1] == "--pack":
        sys.exit(0 if pack_folder(Path(sys.argv[2]), Path(sys.argv[3])) else 1)
