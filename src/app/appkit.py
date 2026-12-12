"""Nyvorra's app kit (copied next to every app Nyvorra builds, as orbit_appkit.py).

Apps use it for their window and for anything that changes files. It keeps files safe:
  - nothing is ever deleted or overwritten: moves and copies pick a free name ("photo (2).jpg"),
  - "removing" a file moves it into a "Removed by app" folder next to it,
  - every change is written to an undo list, so undo_last() puts things back,
  - while Nyvorra checks an app (ORBIT_APP_CHECK=1), changes are only pretended.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

CHECKING = os.environ.get("ORBIT_APP_CHECK") == "1"
REMOVED_FOLDER = "Removed by app"

KINDS = {
    "Pictures": ".jpg .jpeg .png .gif .bmp .webp .heic .heif .tif .tiff .svg .ico .raw .cr2 .nef .avif",
    "Videos": ".mp4 .mov .avi .mkv .webm .m4v .wmv .flv .3gp",
    "Music": ".mp3 .wav .flac .m4a .aac .ogg .wma .aiff .mid .midi",
    "Documents": ".pdf .doc .docx .txt .rtf .odt .pages .xls .xlsx .csv .ods .numbers .ppt .pptx .key .odp .md .epub",
    "Archives": ".zip .rar .7z .tar .gz .tgz .bz2 .xz .dmg .iso",
    "Code": ".py .js .mjs .ts .html .htm .css .json .xml .java .c .cpp .h .cs .lua .luau .rb .go .rs .sh .ps1 .ipynb .scad",
    "Apps": ".exe .msi .app .pkg .apk .command .bat .jar",
    "3D": ".stl .obj .3mf .gcode .fbx .blend .rbxl .rbxm",
    "Fonts": ".ttf .otf .woff .woff2",
}
_EXT = {e: k for k, v in KINDS.items() for e in v.split()}


# ------------------------------------------------------------------ looking at files (never changes anything)
def kind_of(path) -> str:
    """"Pictures", "Videos", "Music", "Documents", "Archives", "Code", "Apps", "3D", "Fonts" or "Other"."""
    p = Path(path)
    if p.is_dir() and p.suffix.lower() == ".app":
        return "Apps"
    return _EXT.get(p.suffix.lower(), "Other")


def list_files(folder, recursive: bool = False, include_hidden: bool = False) -> list[Path]:
    """The files in a folder (not folders), sorted by name. Skips the app's own "Removed by app" folder."""
    folder = Path(folder)
    out = []
    if not folder.is_dir():
        return out
    it = folder.rglob("*") if recursive else folder.iterdir()
    for p in it:
        try:
            rel = p.relative_to(folder).parts
            if REMOVED_FOLDER in rel[:-1]:
                continue
            if not include_hidden and any(x.startswith(".") for x in rel):
                continue
            if p.is_file():
                out.append(p)
        except OSError:
            continue
    return sorted(out, key=lambda p: str(p).lower())


def list_folders(folder) -> list[Path]:
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted((p for p in folder.iterdir() if p.is_dir() and not p.name.startswith(".")),
                  key=lambda p: p.name.lower())


def human_size(n) -> str:
    n = float(n or 0)
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{int(n)} bytes" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def file_info(path) -> dict:
    """name, folder, size (bytes), size_text, modified (datetime), kind, ext"""
    p = Path(path)
    st = p.stat()
    return {"name": p.name, "folder": str(p.parent), "size": st.st_size, "size_text": human_size(st.st_size),
            "modified": datetime.fromtimestamp(st.st_mtime), "kind": kind_of(p), "ext": p.suffix.lower()}


def folder_size(folder) -> int:
    return sum(f.stat().st_size for f in list_files(folder, recursive=True, include_hidden=True))


def read_text(path, limit: int = 2_000_000) -> str:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read(limit)


def free_name(dest) -> Path:
    """dest itself if nothing is there yet, otherwise "name (2).ext", "name (3).ext" ..."""
    dest = Path(dest)
    if not dest.exists():
        return dest
    stem, ext = dest.stem, dest.suffix
    if dest.is_dir() and not ext:
        stem = dest.name
    n = 2
    while True:
        cand = dest.with_name(f"{stem} ({n}){ext}")
        if not cand.exists():
            return cand
        n += 1


# ------------------------------------------------------------------ planning (a list of (from, to) pairs)
def plan_moves(files, dest_for) -> list[tuple[Path, Path]]:
    """dest_for(path) gives the folder each file should go to (or None to leave it). Returns (from, to) pairs,
    with names that don't clash, ready for preview() and apply_moves()."""
    plan, taken = [], set()
    for f in files:
        f = Path(f)
        folder = dest_for(f)
        if folder is None:
            continue
        folder = Path(folder)
        if folder.resolve() == f.parent.resolve():
            continue
        to = folder / f.name
        n = 2
        while to.exists() or str(to).lower() in taken:
            to = folder / f"{f.stem} ({n}){f.suffix}"
            n += 1
        taken.add(str(to).lower())
        plan.append((f, to))
    return plan


def plan_by_kind(folder, files=None) -> list[tuple[Path, Path]]:
    """Each file into a folder named after its kind: Pictures, Videos, Music, Documents ..."""
    folder = Path(folder)
    files = list_files(folder) if files is None else files
    return plan_moves(files, lambda f: folder / kind_of(f))


def plan_by_extension(folder, files=None) -> list[tuple[Path, Path]]:
    """Each file into a folder named after its file type: PNG, PDF, MP3 ... ("No type" for none)."""
    folder = Path(folder)
    files = list_files(folder) if files is None else files
    return plan_moves(files, lambda f: folder / (f.suffix[1:].upper() or "No type"))


def plan_by_date(folder, files=None, by: str = "month") -> list[tuple[Path, Path]]:
    """Each file into a folder for the year ("2026") or month ("2026-11") it was last changed."""
    folder = Path(folder)
    files = list_files(folder) if files is None else files

    def where(f):
        d = datetime.fromtimestamp(Path(f).stat().st_mtime)
        return folder / (d.strftime("%Y") if by == "year" else d.strftime("%Y-%m"))
    return plan_moves(files, where)


def find_duplicates(files) -> list[list[Path]]:
    """Groups of files with exactly the same contents (biggest first)."""
    import hashlib
    by_size: dict[int, list[Path]] = {}
    for f in files:
        try:
            by_size.setdefault(Path(f).stat().st_size, []).append(Path(f))
        except OSError:
            pass
    groups = []
    for size, same in by_size.items():
        if len(same) < 2 or size == 0:
            continue
        by_hash: dict[str, list[Path]] = {}
        for f in same:
            h = hashlib.sha256()
            try:
                with open(f, "rb") as fh:
                    for chunk in iter(lambda: fh.read(1 << 20), b""):
                        h.update(chunk)
            except OSError:
                continue
            by_hash.setdefault(h.hexdigest(), []).append(f)
        groups += [g for g in by_hash.values() if len(g) > 1]
    return sorted(groups, key=lambda g: -g[0].stat().st_size)


# ------------------------------------------------------------------ changing files (with undo)
def _undo_file() -> Path:
    here = Path(sys.argv[0]).resolve().parent if sys.argv and sys.argv[0] else Path.cwd()
    if os.access(here, os.W_OK):
        return here / "undo.json"
    d = Path.home() / ".orbit-apps"
    d.mkdir(exist_ok=True)
    return d / f"undo-{here.name}.json"


def _load_undo() -> list:
    try:
        return json.loads(_undo_file().read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_undo(batches: list) -> None:
    try:
        _undo_file().write_text(json.dumps(batches[-30:], indent=1), encoding="utf-8")
    except OSError:
        pass


def _record(label: str, moves: list, made: list, copies: list | None = None) -> None:
    if not moves and not made and not copies:
        return
    b = _load_undo()
    b.append({"label": label or "Change", "time": time.time(), "moves": [[str(a), str(c)] for a, c in moves],
              "made": [str(x) for x in made], "copies": [str(x) for x in (copies or [])]})
    _save_undo(b)


def _mkdirs(folder: Path, made: list) -> None:
    missing = []
    p = folder
    while not p.exists():
        missing.append(p)
        p = p.parent
    folder.mkdir(parents=True, exist_ok=True)
    made += reversed(missing)


def apply_moves(plan, label: str = "Moved files", progress=None) -> int:
    """Moves files as planned (from plan_moves/plan_by_kind/...). Never overwrites: if a name is taken by now,
    a free name is used. Returns how many moved. undo_last() puts them back."""
    plan = list(plan)
    if CHECKING:
        return len(plan)
    moved, made = [], []
    for k, (src, dst) in enumerate(plan):
        src, dst = Path(src), Path(dst)
        try:
            if not src.exists():
                continue
            _mkdirs(dst.parent, made)
            dst = free_name(dst)
            shutil.move(str(src), str(dst))
            moved.append((src, dst))
        except OSError:
            continue
        if progress:
            progress(k + 1, len(plan))
    _record(label, moved, made)
    return len(moved)


def copy_files(plan, label: str = "Copied files", progress=None) -> int:
    """Copies files as (from, to) pairs. Never overwrites. undo_last() removes the copies again."""
    plan = list(plan)
    if CHECKING:
        return len(plan)
    done, made = [], []
    for k, (src, dst) in enumerate(plan):
        src, dst = Path(src), Path(dst)
        try:
            if not src.is_file():
                continue
            _mkdirs(dst.parent, made)
            dst = free_name(dst)
            shutil.copy2(str(src), str(dst))
            done.append(dst)
        except OSError:
            continue
        if progress:
            progress(k + 1, len(plan))
    _record(label, [], made, done)
    return len(done)


def remove_files(paths, label: str = "Removed files") -> int:
    """'Removes' files by moving each into a "Removed by app" folder next to it (nothing is deleted).
    undo_last() puts them back."""
    plan = [(Path(p), Path(p).parent / REMOVED_FOLDER / Path(p).name) for p in paths]
    return apply_moves(plan, label)


def rename_file(path, new_name: str, label: str = "Renamed a file") -> Path | None:
    """Renames a file in its folder (a free name is used if new_name is taken). Returns the new path."""
    p = Path(path)
    new_name = "".join(c for c in str(new_name) if c not in '\\/:*?"<>|').strip() or p.name
    if CHECKING:
        return p.with_name(new_name)
    if apply_moves([(p, p.with_name(new_name))], label):
        return Path(_load_undo()[-1]["moves"][-1][1])
    return None


def make_folder(path, label: str = "Made a folder") -> Path:
    p = Path(path)
    if CHECKING or p.exists():
        return p
    made = []
    _mkdirs(p, made)
    _record(label, [], made)
    return p


def write_text_new(path, text: str, label: str = "Saved a file") -> Path:
    """Saves text to a new file (a free name is used if the file exists, so nothing is overwritten)."""
    p = Path(path)
    if CHECKING:
        return p
    made = []
    _mkdirs(p.parent, made)
    p = free_name(p)
    p.write_text(str(text), encoding="utf-8")
    _record(label, [], made, [p])
    return p


def can_undo() -> bool:
    return bool(_load_undo())


def last_change() -> str:
    b = _load_undo()
    return b[-1]["label"] if b else ""


def undo_last() -> int:
    """Puts back the last change this app made. Returns how many files were put back."""
    if CHECKING:
        return 0
    batches = _load_undo()
    if not batches:
        return 0
    b = batches.pop()
    n = 0
    for src, dst in reversed(b.get("moves", [])):
        src, dst = Path(src), Path(dst)
        if dst.exists():
            try:
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dst), str(free_name(src)))
                n += 1
            except OSError:
                pass
    for c in b.get("copies", []):          # copies and saved files this app made: back out of the way
        c = Path(c)
        if c.is_file():
            try:
                bin_ = c.parent / REMOVED_FOLDER
                bin_.mkdir(exist_ok=True)
                shutil.move(str(c), str(free_name(bin_ / c.name)))
                n += 1
            except OSError:
                pass
    for d in sorted(b.get("made", []), key=len, reverse=True):     # folders it made, if they're empty again
        try:
            Path(d).rmdir()
        except OSError:
            pass
    _save_undo(batches)
    return n


def open_path(path) -> None:
    """Shows a file or folder in Explorer / Finder."""
    if CHECKING:
        return
    p = str(Path(path))
    if sys.platform.startswith("win"):
        os.startfile(p)  # noqa: S606 - opening in Explorer is the point
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


# ------------------------------------------------------------------ window, look and dialogs (tkinter)
BG, PANEL, LINE, FG, SOFT, ACCENT = "#0b0b0c", "#161618", "#2a2a2e", "#f2f2f3", "#a1a1a8", "#ffffff"
FONT = ("Segoe UI", 10) if sys.platform.startswith("win") else (".AppleSystemUIFont", 13) \
    if sys.platform == "darwin" else ("DejaVu Sans", 10)


def window(title: str, size: str = "820x560"):
    """The app's main window, in Nyvorra's dark look. Call .mainloop() on it at the end of main()."""
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title(title)
    root.geometry(size)
    root.minsize(420, 320)
    root.configure(bg=BG)
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except Exception:
        pass
    big = (FONT[0], FONT[1] + 8, "bold")
    st.configure(".", background=BG, foreground=FG, fieldbackground=PANEL, font=FONT, bordercolor=LINE,
                 lightcolor=LINE, darkcolor=LINE, troughcolor=PANEL, focuscolor=LINE)
    st.configure("TFrame", background=BG)
    st.configure("Card.TFrame", background=PANEL)
    st.configure("TLabel", background=BG, foreground=FG)
    st.configure("Card.TLabel", background=PANEL, foreground=FG)
    st.configure("Soft.TLabel", background=BG, foreground=SOFT)
    st.configure("Title.TLabel", background=BG, foreground=FG, font=big)
    st.configure("TButton", background=PANEL, foreground=FG, padding=(14, 7), borderwidth=1, relief="flat")
    st.map("TButton", background=[("active", LINE), ("disabled", BG)], foreground=[("disabled", "#55555c")])
    st.configure("Accent.TButton", background=ACCENT, foreground="#000000")
    st.map("Accent.TButton", background=[("active", "#d9d9dc"), ("disabled", LINE)],
           foreground=[("disabled", "#77777e")])
    st.configure("TCheckbutton", background=BG, foreground=FG)
    st.configure("TRadiobutton", background=BG, foreground=FG)
    st.configure("TEntry", fieldbackground=PANEL, foreground=FG, insertcolor=FG, padding=6)
    st.configure("TCombobox", fieldbackground=PANEL, foreground=FG, background=PANEL, arrowcolor=FG, padding=5)
    st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG, rowheight=26, borderwidth=0)
    st.configure("Treeview.Heading", background=BG, foreground=SOFT, relief="flat", padding=(6, 6))
    st.map("Treeview", background=[("selected", "#2f2f35")], foreground=[("selected", FG)])
    st.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=PANEL, thickness=6)
    st.configure("Vertical.TScrollbar", background=PANEL, arrowcolor=SOFT)
    root.option_add("*Font", FONT)
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    return root


def header(parent, title: str, subtitle: str = ""):
    """A big title with a grey line under it. Returns the frame (already packed at the top)."""
    from tkinter import ttk
    f = ttk.Frame(parent, padding=(18, 16, 18, 6))
    f.pack(fill="x")
    ttk.Label(f, text=title, style="Title.TLabel").pack(anchor="w")
    if subtitle:
        ttk.Label(f, text=subtitle, style="Soft.TLabel", wraplength=760, justify="left").pack(anchor="w", pady=(4, 0))
    return f


def button(parent, text: str, command, primary: bool = False):
    from tkinter import ttk
    return ttk.Button(parent, text=text, command=command, style="Accent.TButton" if primary else "TButton")


def table(parent, columns: list[str], widths: list[int] | None = None, height: int = 12):
    """A list with columns and a scroll bar. Returns the Treeview (add rows with .insert("", "end", values=...))."""
    from tkinter import ttk
    box = ttk.Frame(parent)
    box.pack(fill="both", expand=True, padx=18, pady=8)
    tv = ttk.Treeview(box, columns=columns, show="headings", height=height)
    for k, c in enumerate(columns):
        tv.heading(c, text=c)
        tv.column(c, width=(widths[k] if widths and k < len(widths) else 160), anchor="w", stretch=True)
    sb = ttk.Scrollbar(box, orient="vertical", command=tv.yview)
    tv.configure(yscrollcommand=sb.set)
    tv.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return tv


def clear(tv) -> None:
    for item in tv.get_children():
        tv.delete(item)


def pick_folder(title: str = "Pick a folder", start=None) -> Path | None:
    if CHECKING:
        return None
    from tkinter import filedialog
    p = filedialog.askdirectory(title=title, initialdir=str(start or Path.home()))
    return Path(p) if p else None


def pick_files(title: str = "Pick files", start=None) -> list[Path]:
    if CHECKING:
        return []
    from tkinter import filedialog
    ps = filedialog.askopenfilenames(title=title, initialdir=str(start or Path.home()))
    return [Path(p) for p in ps]


def ask(question: str, title: str = "Are you sure?") -> bool:
    if CHECKING:
        return False
    from tkinter import messagebox
    return bool(messagebox.askyesno(title, question))


def info(message: str, title: str = "Done") -> None:
    if CHECKING:
        return
    from tkinter import messagebox
    messagebox.showinfo(title, message)


def warn(message: str, title: str = "Heads up") -> None:
    if CHECKING:
        return
    from tkinter import messagebox
    messagebox.showwarning(title, message)


def preview(parent, plan, title: str = "Check before anything moves") -> bool:
    """Shows every (from, to) pair in a window with Go ahead / Cancel. True when the user says go ahead."""
    plan = list(plan)
    if CHECKING:
        return False
    if not plan:
        info("There's nothing to change.", "All tidy")
        return False
    import tkinter as tk
    from tkinter import ttk
    win = tk.Toplevel(parent)
    win.title(title)
    win.configure(bg=BG)
    win.geometry("760x460")
    win.transient(parent)
    header(win, title, f"{len(plan)} file{'s' if len(plan) != 1 else ''} will move. Nothing is deleted, and "
                       "you can undo it afterwards.")
    tv = table(win, ["File", "Goes to"], [300, 420])
    for src, dst in plan[:3000]:
        tv.insert("", "end", values=(Path(src).name, str(Path(dst).parent)))
    answer = {"go": False}
    row = ttk.Frame(win, padding=(18, 8, 18, 16))
    row.pack(fill="x")

    def done(go):
        answer["go"] = go
        win.destroy()
    button(row, "Go ahead", lambda: done(True), primary=True).pack(side="right")
    button(row, "Cancel", lambda: done(False)).pack(side="right", padx=8)
    win.grab_set()
    parent.wait_window(win)
    return answer["go"]
