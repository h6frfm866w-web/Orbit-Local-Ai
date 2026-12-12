"""App mode: Nyvorra writes small desktop apps in Python (tkinter windows) and checks them before saving.

Apps change files only through the kit (appkit.py, copied next to each app as orbit_appkit.py), which never
deletes or overwrites anything and can undo every change. The checks here make sure the code sticks to that,
then the app is started hidden with the kit in "pretend" mode, to catch mistakes before you see them.
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

NO_WINDOW = 0x08000000 if os.name == "nt" else 0

KIT_DOC = """\
import orbit_appkit as kit      # Nyvorra's kit. Use it for the window and for ANY change to files.

Window and look (dark, like Nyvorra):
  root = kit.window("Title", "900x600")       # a tk.Tk() already styled; end main() with root.mainloop()
  kit.header(parent, "Big title", "one line explaining the app")   # packs itself at the top
  kit.button(parent, "Text", command, primary=False)   # returns a ttk.Button (you pack/grid it)
  tv = kit.table(parent, ["Name", "Size"], [300, 100])  # a ttk.Treeview with a scroll bar, packed; kit.clear(tv)
  Styles you can use: ttk.Label(..., style="Title.TLabel" | "Soft.TLabel"), ttk.Frame(..., style="Card.TFrame")
  kit.BG, kit.PANEL, kit.FG, kit.SOFT are the colors (use them for tk widgets like tk.Text or tk.Canvas)
Dialogs:
  kit.pick_folder("title", start) -> Path or None      kit.pick_files("title") -> [Path]
  kit.ask("question?") -> bool    kit.info("message")    kit.warn("message")
  kit.preview(root, plan) -> bool   # shows every planned move; ALWAYS call before kit.apply_moves
Looking at files (never changes anything):
  kit.list_files(folder, recursive=False) -> [Path]    kit.list_folders(folder) -> [Path]
  kit.kind_of(path) -> "Pictures"|"Videos"|"Music"|"Documents"|"Archives"|"Code"|"Apps"|"3D"|"Fonts"|"Other"
  kit.file_info(path) -> {name, folder, size, size_text, modified (datetime), kind, ext}
  kit.human_size(bytes) -> "2.4 MB"    kit.folder_size(folder)    kit.read_text(path)
  kit.find_duplicates(files) -> [[Path, Path, ...], ...]   (same contents)
Planning moves: a plan is a list of (from_path, to_path) pairs
  kit.plan_by_kind(folder, files=None)       -> folder/Pictures/x.jpg, folder/Music/y.mp3 ...
  kit.plan_by_extension(folder, files=None)  -> folder/PNG/x.png, folder/PDF/y.pdf ...
  kit.plan_by_date(folder, files=None, by="month"|"year") -> folder/2026-11/x.jpg ...
  kit.plan_moves(files, dest_for)            # dest_for(path) returns the target folder, or None to leave it
Changing files (never deletes or overwrites, every change can be undone):
  kit.apply_moves(plan, "what happened") -> count     kit.copy_files(plan, "what happened") -> count
  kit.remove_files(paths) -> count     # moves them into a "Removed by app" folder (never deletes)
  kit.rename_file(path, "new name.ext") -> Path    kit.make_folder(path)
  kit.write_text_new(path, text) -> Path   # saves a NEW file (a free name if it exists)
  kit.undo_last() -> count    kit.can_undo() -> bool    kit.last_change() -> str
  kit.open_path(path)        # shows a file or folder in Explorer/Finder
"""

APP_SYSTEM = f"""You build small, good-looking desktop apps for Windows and Mac with Python 3 and tkinter.
Write ONE complete Python file in a single ```python code block, then one short sentence on how to use the app.

Rules (Nyvorra checks every one and refuses the app otherwise):
- Only Python's built-in modules plus orbit_appkit. No pip packages (no PIL, pandas, requests, PyQt ...).
- Everything happens inside functions. The file ends with:
      if __name__ == "__main__":
          main()
  Nothing else runs at the top level except imports, constants (numbers, text, lists, dicts) and def/class.
- Files are changed ONLY with the kit (apply_moves, copy_files, remove_files, rename_file, make_folder,
  write_text_new). Never delete anything. Never use os.remove, os.unlink, os.rename, os.replace, shutil,
  open() for writing, Path.write_text/unlink/rename/rmdir. Reading files with open(path) or kit.read_text is fine.
- Before moving, removing or renaming files: show the plan with kit.preview(root, plan) and only go ahead if it
  returns True. Offer an Undo button that calls kit.undo_last().
- No internet, no subprocess, no os.system, no eval/exec.
- Use ttk widgets, kit.window(), kit.header() and kit.button() so the app looks like Nyvorra: dark, clean, with
  clear labels, a primary button for the main action, and a status line. Keep the window resizable.
- Long jobs: update a status label and call root.update_idletasks() now and then so the window stays alive.
- Write clear, working code: every name you use must be defined or imported; pick ONE of pack or grid inside
  each frame (never both in the same parent).

The kit:
{KIT_DOC}"""

FIX_SYSTEM = APP_SYSTEM + """
You are fixing an app that didn't pass Nyvorra's checks. Return the WHOLE corrected file in one ```python block.
Fix every problem listed. Keep everything else that works."""

# What apps may not use (the kit does these things safely instead).
BAD_MODULES = {"subprocess", "socket", "urllib", "http", "requests", "ftplib", "smtplib", "ctypes", "winreg",
               "shutil", "multiprocessing", "webbrowser", "pickle", "marshal", "importlib", "telnetlib",
               "asyncio", "ssl", "signal", "pty"}
BAD_CALLS = {"os.remove", "os.unlink", "os.rmdir", "os.removedirs", "os.rename", "os.renames", "os.replace",
             "os.system", "os.popen", "os.startfile", "os.kill", "os.chmod", "os.chown", "os.truncate",
             "os.execv", "os.execl", "os.execvp", "os.execlp", "os.spawnl", "os.spawnv", "os.fork",
             "os.makedirs", "os.mkdir", "os.link", "os.symlink", "os.putenv",
             "eval", "exec", "compile", "__import__", "globals", "breakpoint"}
BAD_METHODS = {"unlink": "deletes a file", "rmdir": "deletes a folder", "write_text": "overwrites a file",
               "write_bytes": "overwrites a file", "rename": "renames without undo", "touch": "makes files",
               "mkdir": "makes folders without undo", "chmod": "changes file permissions",
               "symlink_to": "makes links", "hardlink_to": "makes links"}
SAFE_TOP_CALLS = {"dict", "list", "set", "tuple", "frozenset", "Path", "str", "int", "float", "sorted", "range",
                  "re.compile", "os.path.join", "os.path.expanduser", "Path.home", "datetime", "timedelta",
                  "namedtuple", "collections.namedtuple", "field", "dataclass", "OrderedDict", "defaultdict",
                  "os.environ.get", "os.getenv", "platform.system"}


def extract_code(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    blocks = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", text, flags=re.S)
    if blocks:
        return max(blocks, key=len).strip() + "\n"
    m = re.search(r"```(?:python|py)?[ \t]*\n(.*)$", text, flags=re.S)       # cut off before the closing fence
    return (m.group(1).strip() + "\n") if m else ""


def intro_of(text: str) -> str:
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    t = re.sub(r"```.*?```", "", t, flags=re.S)
    return " ".join(t.split())[:400]


def title_of(code: str, ask: str) -> str:
    m = re.search(r"kit\.window\(\s*[fr]?[\"']([^\"'{}]{2,60})[\"']", code)
    if m:
        return m.group(1).strip()
    m = re.search(r"\.title\(\s*[\"']([^\"']{2,60})[\"']", code)
    if m:
        return m.group(1).strip()
    words = re.sub(r"[^A-Za-z0-9 ]+", " ", ask).split()[:5]
    return " ".join(w.capitalize() for w in words) or "My app"


def _name(node) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        inner = _name(node.value)
        return f"{inner}.{node.attr}" if inner else node.attr
    if isinstance(node, ast.Call):
        return _name(node.func)
    return ""


def _write_mode(call: ast.Call) -> bool:
    mode = None
    if len(call.args) >= 2 and isinstance(call.args[1], ast.Constant):
        mode = call.args[1].value
    for kw in call.keywords:
        if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
            mode = kw.value.value
    if mode is None:
        return any(kw.arg == "mode" for kw in call.keywords) or (len(call.args) >= 2)  # a mode we can't read
    return isinstance(mode, str) and any(c in mode for c in "wax+")


def static_problems(code: str) -> list[str]:
    """Syntax, the safety rules and the shape of the file. Each problem names its line."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        line = (e.text or "").strip()
        return [f"Line {e.lineno}: syntax error: {e.msg}" + (f" ({line[:80]})" if line else "")]
    out = []
    for node in ast.walk(tree):
        ln = getattr(node, "lineno", 0)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for m in mods:
                if m.split(".")[0] in BAD_MODULES:
                    out.append(f"Line {ln}: don't import {m}; use the kit for files (no internet or programs).")
        elif isinstance(node, ast.Call):
            name = _name(node.func)
            short = name.split(".")[-1]
            if name in BAD_CALLS or (name.startswith("os.") and name in BAD_CALLS):
                out.append(f"Line {ln}: {name}() isn't allowed; use the kit (it never deletes and can undo).")
            elif name in ("open", "io.open", "codecs.open") and _write_mode(node):
                out.append(f"Line {ln}: open() for writing isn't allowed; use kit.write_text_new(path, text).")
            elif isinstance(node.func, ast.Attribute) and short in BAD_METHODS and not name.startswith("kit."):
                out.append(f"Line {ln}: .{short}() {BAD_METHODS[short]}; use the kit instead.")
            elif short in ("system", "popen") and name.startswith("os"):
                out.append(f"Line {ln}: running programs isn't allowed.")
    has_main = any(isinstance(n, ast.FunctionDef) and n.name == "main" for n in tree.body)
    if not has_main:
        out.append("There's no main() function. Put the app in def main(): and end the file with "
                   "if __name__ == \"__main__\": main()")
    guard = any(isinstance(n, ast.If) and "__name__" in ast.dump(n.test) for n in tree.body)
    if not guard:
        out.append('The file must end with: if __name__ == "__main__": main()')
    for n in tree.body:
        if isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(n, ast.If) and "__name__" in ast.dump(n.test):
            continue
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            continue                                          # the docstring
        if isinstance(n, ast.Try) and all(isinstance(x, (ast.Import, ast.ImportFrom, ast.Pass, ast.Assign))
                                          for x in n.body):
            continue
        if isinstance(n, (ast.Assign, ast.AnnAssign)):
            calls = [_name(c.func) for c in ast.walk(n) if isinstance(c, ast.Call)]
            bad = [c for c in calls if c not in SAFE_TOP_CALLS and c.split(".")[-1] not in SAFE_TOP_CALLS]
            if not bad:
                continue
            out.append(f"Line {n.lineno}: {bad[0]}() runs at the top level; move it inside main().")
            continue
        out.append(f"Line {n.lineno}: code runs at the top level; move it inside main().")
    return out


def undefined_names(code: str) -> list[str]:
    """Names used but never defined (with pyflakes, when it's installed)."""
    try:
        from pyflakes import api as pf_api
        from pyflakes import reporter as pf_rep
    except ImportError:
        return []
    import io
    out, err = io.StringIO(), io.StringIO()
    pf_api.check(code, "app.py", pf_rep.Reporter(out, err))
    keep = []
    for line in out.getvalue().splitlines():
        m = re.match(r"app\.py:(\d+):(?:\d+:)?\s*(.*)", line)
        if not m:
            continue
        msg = m.group(2)
        if re.search(r"undefined name|may be undefined|referenced before assignment|unable to detect undefined"
                     r"|redefinition of unused .* from line|f-string is missing placeholders", msg):
            if "f-string" in msg or "redefinition" in msg:
                continue
            keep.append(f"Line {m.group(1)}: {msg}")
    return keep[:12]


# Started hidden, with the kit pretending: the window is built and run for a moment, then closed.
_CHECK = r"""
import os, runpy, sys, traceback
os.environ["ORBIT_APP_CHECK"] = "1"
app, kit_dir = sys.argv[1], sys.argv[2]
sys.path.insert(0, kit_dir)
sys.argv = [app]
problems = []
try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog
    _init = tk.Tk.__init__
    def _hidden(self, *a, **k):
        _init(self, *a, **k)
        self.withdraw()
        self.report_callback_exception = lambda et, ev, tb: problems.append("".join(traceback.format_exception(et, ev, tb)))
    tk.Tk.__init__ = _hidden
    _tl = tk.Toplevel.__init__
    def _hidden_tl(self, *a, **k):
        _tl(self, *a, **k)
        self.withdraw()
    tk.Toplevel.__init__ = _hidden_tl
    _loop = tk.Misc.mainloop
    def _short(self, n=0):
        self.after(900, self.quit)
        _loop(self, n)
    tk.Misc.mainloop = _short
    tk.Misc.wait_window = lambda self, w=None: None
    for mod, names in ((filedialog, "askdirectory askopenfilename askopenfilenames asksaveasfilename"),
                       (messagebox, "showinfo showwarning showerror askyesno askokcancel askquestion askyesnocancel askretrycancel"),
                       (simpledialog, "askstring askinteger askfloat")):
        for n in names.split():
            setattr(mod, n, lambda *a, **k: None)
    has_tk = True
except Exception:
    has_tk = False
try:
    ns = runpy.run_path(app, run_name="orbit_check")
    if not callable(ns.get("main")):
        problems.append("There's no main() function.")
    elif has_tk:
        ns["main"]()
except SystemExit:
    pass
except Exception:
    tb = traceback.format_exc()
    lines = [l for l in tb.splitlines() if 'File "' + app + '"' in l or not l.startswith("  File")]
    problems.append("\n".join(lines[-8:]))
for p in problems:
    print("NYVORRA-APP-PROBLEM " + p.replace("\n", "\\n"))
print("NYVORRA-APP-CHECKED")
"""


def run_check(app_file: Path, kit_dir: Path, python: str, timeout: int = 40) -> list[str]:
    """Starts the app hidden for about a second. Returns the errors it hit (with line numbers)."""
    script = app_file.parent / "_orbit_check.py"
    script.write_text(_CHECK, encoding="utf-8")
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    try:
        r = subprocess.run([python, str(script), str(app_file), str(kit_dir)], capture_output=True, text=True,
                           timeout=timeout, cwd=str(app_file.parent), env=env, creationflags=NO_WINDOW)
        out = (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return ["The app didn't finish starting within 40 seconds. It may be doing a long job when it opens, or "
                "waiting forever; start long jobs from a button instead."]
    finally:
        script.unlink(missing_ok=True)
    probs = [ln[len("NYVORRA-APP-PROBLEM "):].replace("\\n", "\n") for ln in out.splitlines()
             if ln.startswith("NYVORRA-APP-PROBLEM ")]
    if "NYVORRA-APP-CHECKED" not in out and not probs:
        tail = "\n".join(out.strip().splitlines()[-6:])
        probs = [f"The app crashed while starting:\n{tail}" if tail else "The app crashed while starting."]
    nice = []
    for p in probs:
        p = re.sub(r'File "[^"]*?app\.py", line (\d+), in (\S+)', r"line \1 (in \2)", p)
        p = re.sub(r"ModuleNotFoundError: No module named '([^']+)'",
                   r"It uses \1, which isn't part of Python. Use only built-in modules and the kit.", p)
        nice.append(_tidy(p)[:900])
    return nice[:6]


def _tidy(p: str) -> str:
    """'Line 12 (in main): the code' plus the error, instead of a whole traceback."""
    lines = p.splitlines()
    where = []
    for k, ln in enumerate(lines):
        m = re.search(r"line (\d+) \(in (\S+)\)", ln)
        if m:
            code = lines[k + 1].strip() if k + 1 < len(lines) else ""
            where.append(f"Line {m.group(1)} (in {m.group(2)}): {code}")
    last = next((x.strip() for x in reversed(lines) if x.strip() and not set(x.strip()) <= set("^~ ")), "")
    last = re.sub(r"^_tkinter\.TclError", "TclError", last)
    return ("\n".join(where[-2:]) + "\n" + last) if where else p.strip()


def check_app(code: str, folder: Path, python: str, kit_src: Path) -> list[str]:
    probs = static_problems(code)
    if probs:
        return probs
    probs = undefined_names(code)
    if probs:
        return probs
    folder.mkdir(parents=True, exist_ok=True)
    install_kit(folder, kit_src)
    (folder / "app.py").write_text(code, encoding="utf-8")
    return run_check(folder / "app.py", folder, python)


def install_kit(folder: Path, kit_src: Path) -> None:
    shutil.copyfile(kit_src, folder / "orbit_appkit.py")


def design_messages(ask: str, previous_code: str | None) -> list[dict]:
    if previous_code:
        user = (f"Here is the app so far:\n```python\n{previous_code}```\n\nChange it like this: {ask}\n"
                "Return the whole updated file.")
    else:
        user = f"Build this app: {ask}"
    return [{"role": "system", "content": APP_SYSTEM}, {"role": "user", "content": user}]


def fix_messages(ask: str, code: str, problems: list[str]) -> list[dict]:
    numbered = "\n".join(f"{k + 1:4d}  {line}" for k, line in enumerate(code.splitlines()))
    probs = "\n".join(f"- {p}" for p in problems)
    return [{"role": "system", "content": FIX_SYSTEM},
            {"role": "user", "content": f"The app should do this: {ask}\n\nThe file (line numbers on the left, "
                                        f"not part of the code):\n{numbered}\n\nProblems Nyvorra found:\n{probs}\n\n"
                                        "Return the whole fixed file in one ```python block."}]


def slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", text or "app").strip("-").lower()
    return (s or "app")[:40]


def save_app(apps_dir: Path, title: str, ask: str, code: str, kit_src: Path, intro: str = "",
             app_id: str | None = None) -> dict:
    """Saves (or updates) an app in apps_dir/<id>/ with app.py, the kit and app.json."""
    from datetime import datetime
    app_id = app_id or f"{slug(title)}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    d = apps_dir / app_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "app.py").write_text(code, encoding="utf-8")
    install_kit(d, kit_src)
    meta_file = d / "app.json"
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    except Exception:
        meta = {"created": datetime.now().isoformat(timespec="seconds")}
    meta.update(id=app_id, title=title, ask=ask, intro=intro, lines=len(code.splitlines()),
                updated=datetime.now().isoformat(timespec="seconds"))
    meta_file.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    (d / "How to open.txt").write_text(textwrap.dedent(f"""\
        {title}
        Made by Nyvorra. Open it from Nyvorra (App mode, My apps), or with Python 3:
            python app.py
        Keep orbit_appkit.py next to app.py. The app never deletes files, and Undo puts its changes back.
        """), encoding="utf-8")
    return meta


def list_apps(apps_dir: Path) -> list[dict]:
    out = []
    if apps_dir.exists():
        for d in apps_dir.iterdir():
            try:
                meta = json.loads((d / "app.json").read_text(encoding="utf-8"))
                if (d / "app.py").exists():
                    out.append(meta)
            except Exception:
                continue
    return sorted(out, key=lambda m: m.get("updated", ""), reverse=True)


def gui_python(python: str) -> str:
    """pythonw.exe on Windows, so no black window opens with the app."""
    p = Path(python)
    if os.name == "nt":
        w = p.with_name("pythonw.exe")
        if w.exists():
            return str(w)
    return python


def open_app(app_dir: Path, python: str) -> None:
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200      # detached, own process group
    else:
        kw["start_new_session"] = True
    subprocess.Popen([gui_python(python), str(app_dir / "app.py")], cwd=str(app_dir), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **kw)


def app_zip(app_dir: Path) -> bytes:
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("app.py", "orbit_appkit.py", "How to open.txt"):
            if (app_dir / name).exists():
                z.write(app_dir / name, f"{app_dir.name}/{name}")
    return buf.getvalue()


def starter_apps() -> dict[str, dict]:
    """Apps that come with Nyvorra."""
    here = Path(__file__).resolve().parent
    return {"file-organizer": {"title": "File Organizer", "file": here / "starter_file_organizer.py",
                               "ask": "A file organizer that sorts a folder into Pictures, Videos, Music, Documents "
                                      "and more, finds duplicates, and can undo",
                               "intro": "Sorts a messy folder into neat folders, finds duplicate files, and can undo."}}


def install_starters(apps_dir: Path, kit_src: Path) -> None:
    for app_id, s in starter_apps().items():
        if not (apps_dir / app_id / "app.py").exists() and s["file"].exists():
            save_app(apps_dir, s["title"], s["ask"], s["file"].read_text(encoding="utf-8"), kit_src, s["intro"],
                     app_id=app_id)
