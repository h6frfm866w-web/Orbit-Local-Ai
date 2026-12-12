"""The song maker: ACE-Step 1.5 (MIT licence), songs with or without singing, from a style and lyrics.

It runs in its own Python environment in runtime/acestep (it needs newer libraries than the picture engine), as a
small server on this computer only (127.0.0.1, with a random key). Nyvorra sets it up the first time a song is made:
the program from GitHub (a fixed version), its libraries with uv, then the models from Hugging Face (about 10 GB).
The server is stopped again after 10 minutes without songs, so the graphics card is free for everything else.
"""
from __future__ import annotations

import io
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import httpx

ACE_COMMIT = "ca1e85fe9430179831e6bc6be790c332190a3866"          # ACE-Step 1.5, 2026-08-29
ACE_ZIP = f"https://codeload.github.com/ACE-Step/ACE-Step-1.5/zip/{ACE_COMMIT}"
PORT = int(os.environ.get("ORBIT_SONG_PORT", "8011"))
IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
NO_WINDOW = 0x08000000 if IS_WIN else 0
IDLE_STOP = 600                      # seconds without songs before the song server is stopped
NEED_FREE_GB = 25


class SongEngine:
    def __init__(self, root: Path, data: Path):
        self.root = root
        self.dir = root / "runtime" / "acestep"
        self.data = data
        self.proc: subprocess.Popen | None = None
        self.key = secrets.token_urlsafe(18)
        self.setup_state = {"state": "idle", "message": "", "gb": 0.0, "total": 16.0}
        self.state = {"busy": False, "phase": "", "started": 0.0}
        self.last_used = 0.0
        self.lock = threading.Lock()                    # one song at a time
        self._setup_lock = threading.Lock()
        threading.Thread(target=self._idle_loop, daemon=True).start()

    # ------------------------------------------------------------------ where things are
    def python(self) -> Path:
        override = os.environ.get("ORBIT_ACE_PYTHON")
        if override:
            return Path(override)
        return self.dir / ".venv" / ("Scripts/python.exe" if IS_WIN else "bin/python")

    def installed(self) -> bool:
        return (self.dir / "orbit-ready.json").exists() and self.python().exists()

    def url(self, path: str = "") -> str:
        return f"http://127.0.0.1:{PORT}{path}"

    # ------------------------------------------------------------------ setup
    def _uv(self, python: str) -> list[str]:
        uv = self.root / "runtime" / "uv" / ("uv.exe" if IS_WIN else "uv")
        if uv.exists():
            return [str(uv)]
        found = shutil.which("uv")
        if found:
            return [found]
        subprocess.run([python, "-m", "pip", "install", "--quiet", "uv"], capture_output=True, timeout=600,
                       creationflags=NO_WINDOW)
        return [python, "-m", "uv"]

    def _size_gb(self) -> float:
        total = 0
        for base in (self.dir, self.root / "runtime" / "uv-cache"):
            if base.exists():
                for dirpath, _dirs, files in os.walk(base):
                    for f in files:
                        try:
                            total += os.path.getsize(os.path.join(dirpath, f))
                        except OSError:
                            pass
        return round(total / 1024 ** 3, 2)

    def _run(self, cmd: list[str], log, env: dict, cwd: Path, timeout: int) -> int:
        log.write(f"\n$ {' '.join(cmd)}\n")
        log.flush()
        p = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=log, stderr=subprocess.STDOUT,
                             creationflags=NO_WINDOW)
        start = time.time()
        while p.poll() is None:
            time.sleep(2)
            self.setup_state["gb"] = self._size_gb()
            if time.time() - start > timeout:
                p.kill()
                return -9
        return p.returncode

    def setup(self, python: str) -> bool:
        """Gets the song maker ready. Safe to run again: it carries on where it stopped."""
        if not self._setup_lock.acquire(blocking=False):
            while self._setup_lock.locked():
                time.sleep(2)
            return self.installed()
        st = self.setup_state
        try:
            st.update(state="running", message="Starting", gb=self._size_gb())
            free = shutil.disk_usage(self.root).free / 1024 ** 3
            if free < NEED_FREE_GB and not self.installed():
                st.update(state="error", message=f"The song maker needs about 20 GB of free space, and this computer "
                                                 f"has {free:.0f} GB free. Make some room and try again.")
                return False
            self.dir.mkdir(parents=True, exist_ok=True)
            logf = self.data / "song-setup-log.txt"
            env = dict(os.environ, PYTHONUTF8="1", HF_HUB_DISABLE_TELEMETRY="1", ACESTEP_DOWNLOAD_SOURCE="huggingface",
                       UV_PYTHON_INSTALL_DIR=str(self.root / "runtime" / "uv-python"),
                       UV_CACHE_DIR=str(self.root / "runtime" / "uv-cache"), UV_LINK_MODE="copy")
            env.pop("HF_HUB_OFFLINE", None)
            env.pop("VIRTUAL_ENV", None)
            with open(logf, "a", encoding="utf-8") as log:
                log.write(f"\n==== {time.strftime('%Y-%m-%d %H:%M:%S')} song maker setup\n")
                if not (self.dir / "pyproject.toml").exists():
                    st["message"] = "Downloading the song maker (ACE-Step 1.5)"
                    data = None
                    for attempt in range(4):
                        try:
                            with httpx.Client(timeout=httpx.Timeout(120, connect=20), follow_redirects=True) as cl:
                                r = cl.get(os.environ.get("ORBIT_ACE_ZIP") or ACE_ZIP)
                                r.raise_for_status()
                                data = r.content
                            break
                        except Exception as e:
                            log.write(f"download try {attempt + 1}: {e}\n")
                            time.sleep(10)
                    if not data:
                        st.update(state="error", message="Couldn't download the song maker from GitHub. Check the "
                                                         "internet and try again.")
                        return False
                    z = zipfile.ZipFile(io.BytesIO(data))
                    for info in z.infolist():
                        parts = info.filename.split("/", 1)
                        if len(parts) < 2 or not parts[1] or ".." in parts[1]:
                            continue
                        dest = self.dir / parts[1]
                        if info.is_dir():
                            dest.mkdir(parents=True, exist_ok=True)
                        else:
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            dest.write_bytes(z.read(info))
                if not self.python().exists() or not (self.dir / "orbit-libs.json").exists():
                    st["message"] = "Installing the song maker's libraries (5 to 20 minutes, about 5 GB)"
                    uv = self._uv(python)
                    code = 1
                    for attempt in range(3):
                        code = self._run(uv + ["sync", "--frozen", "--python", "3.11"], log, env, self.dir, 3600)
                        if code == 0:
                            break
                        time.sleep(15)
                    if code != 0:
                        st.update(state="error", message="The song maker's libraries didn't install. The details are "
                                                         "in app/data/song-setup-log.txt. Press Try again.")
                        return False
                    (self.dir / "orbit-libs.json").write_text(json.dumps({"commit": ACE_COMMIT}))
                    self._run(uv + ["cache", "clean"], log, env, self.dir, 600)
                st["message"] = "Downloading the song models (about 10 GB, 10 to 40 minutes)"
                code = 1
                for attempt in range(4):
                    code = self._run([str(self.python()), "-m", "acestep.model_downloader"], log, env, self.dir, 7200)
                    if code == 0:
                        break
                    st["message"] = f"The download stopped. Trying again ({attempt + 2} of 4); it carries on."
                    time.sleep(20)
                if code != 0:
                    st.update(state="error", message="The song models didn't finish downloading. Press Try again; it "
                                                     "carries on where it stopped.")
                    return False
            (self.dir / "orbit-ready.json").write_text(json.dumps({"commit": ACE_COMMIT, "ready": time.time()}))
            st.update(state="done", message="Songs are ready.", gb=self._size_gb())
            return True
        except Exception as e:
            st.update(state="error", message=f"Setting up songs stopped: {e}")
            return False
        finally:
            self._setup_lock.release()

    # ------------------------------------------------------------------ the song server
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def _healthy(self) -> bool:
        try:
            r = httpx.get(self.url("/health"), timeout=3, headers=self._auth(), trust_env=False)
            return r.status_code == 200
        except Exception:
            return False

    def _auth(self) -> dict:
        return {"Authorization": f"Bearer {self.key}"}

    def start(self, on_phase=None) -> None:
        if self.running() and self._healthy():
            return
        self.stop()
        env = dict(os.environ, PYTHONUTF8="1", ACESTEP_API_KEY=self.key, ACESTEP_CONFIG_PATH="acestep-v15-turbo",
                   ACESTEP_INIT_LLM="auto", ACESTEP_DOWNLOAD_SOURCE="huggingface", TOKENIZERS_PARALLELISM="false",
                   HF_HUB_DISABLE_TELEMETRY="1")
        env.pop("HF_HUB_OFFLINE", None)
        env.pop("VIRTUAL_ENV", None)
        if IS_MAC:
            env.update(ACESTEP_LM_BACKEND="mlx", PYTORCH_ENABLE_MPS_FALLBACK="1")
        log = open(self.data / "song-engine-log.txt", "a", encoding="utf-8")
        log.write(f"\n==== {time.strftime('%Y-%m-%d %H:%M:%S')} starting the song server\n")
        log.flush()
        self.proc = subprocess.Popen([str(self.python()), "-m", "acestep.api_server", "--host", "127.0.0.1",
                                      "--port", str(PORT)], cwd=str(self.dir), env=env, stdout=log,
                                     stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        start = time.time()
        while time.time() - start < 1200:                       # the first start loads (and maybe downloads) models
            if self.proc.poll() is not None:
                raise RuntimeError("The song maker stopped while starting. The details are in "
                                   "app/data/song-engine-log.txt.\n" + self.log_tail())
            if self._healthy():
                return
            if on_phase:
                on_phase(f"Starting the song maker ({int(time.time() - start)} s, the first time takes longest)")
            time.sleep(2)
        self.stop()
        raise RuntimeError("The song maker took too long to start.")

    def stop(self) -> None:
        p, self.proc = self.proc, None
        if p is not None and p.poll() is None:
            try:
                p.terminate()
                p.wait(timeout=15)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass

    def log_tail(self, n: int = 6) -> str:
        try:
            lines = (self.data / "song-engine-log.txt").read_text(encoding="utf-8", errors="replace").splitlines()
            return "\n".join(lines[-n:])
        except OSError:
            return ""

    def _idle_loop(self) -> None:
        while True:
            time.sleep(30)
            if self.running() and not self.lock.locked() and time.time() - self.last_used > IDLE_STOP:
                self.stop()

    # ------------------------------------------------------------------ making a song
    def make(self, caption: str, lyrics: str, seconds: float, out: Path, job: dict | None = None,
             on_phase=None) -> dict:
        """Makes one song and saves it as out (mp3). Returns its details, or raises RuntimeError."""
        with self.lock:
            self.state.update(busy=True, phase="Starting", started=time.time())
            try:
                self.start(on_phase)
                body = {"prompt": caption[:500], "lyrics": lyrics[:4000] or "[Instrumental]",
                        "audio_duration": float(max(10, min(600, seconds))), "audio_format": "mp3", "batch_size": 1,
                        "inference_steps": 8, "thinking": False, "use_format": False, "vocal_language": "en",
                        "use_random_seed": True}
                with httpx.Client(timeout=httpx.Timeout(120, connect=10), trust_env=False) as cl:
                    r = cl.post(self.url("/release_task"), json=body, headers=self._auth())
                    d = r.json()
                    tid = ((d or {}).get("data") or {}).get("task_id")
                    if r.status_code != 200 or not tid:
                        raise RuntimeError(f"The song maker didn't take the song: {(d or {}).get('error') or r.text[:200]}")
                    start = time.time()
                    while True:
                        time.sleep(2)
                        self.last_used = time.time()
                        if job is not None and job.get("cancel"):
                            self.stop()
                            raise RuntimeError("Stopped from the task manager.")
                        if self.proc is not None and self.proc.poll() is not None:
                            raise RuntimeError("The song maker stopped while making the song.\n" + self.log_tail())
                        el = int(time.time() - start)
                        msg = f"Making the song ({el // 60}:{el % 60:02d})"
                        self.state["phase"] = msg
                        if on_phase:
                            on_phase(msg)
                        q = cl.post(self.url("/query_result"), json={"task_id_list": [tid]}, headers=self._auth())
                        items = (q.json() or {}).get("data") or []
                        item = items[0] if items else {}
                        status = item.get("status")
                        if status == 2:
                            raise RuntimeError("The song maker couldn't make that song: " +
                                               str(item.get("error") or item.get("result") or "")[:300])
                        if status == 1:
                            res = item.get("result")
                            res = json.loads(res) if isinstance(res, str) else res
                            first = (res or [{}])[0]
                            f = cl.get(self.url(first.get("file", "")), headers=self._auth())
                            if f.status_code != 200 or len(f.content) < 1000:
                                raise RuntimeError("The finished song couldn't be fetched from the song maker.")
                            out.write_bytes(f.content)
                            self.last_used = time.time()
                            return {"metas": first.get("metas") or {}, "seconds": (first.get("metas") or {}).get("duration")}
                        if time.time() - start > 1800:
                            raise RuntimeError("The song took more than 30 minutes, so Nyvorra stopped waiting.")
            finally:
                self.state.update(busy=False, phase="")
