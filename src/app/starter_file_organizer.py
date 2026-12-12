"""File Organizer: sorts a messy folder into neat folders (Pictures, Videos, Music, Documents ...).
Made by Nyvorra. Nothing is deleted, and every change can be undone."""
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import orbit_appkit as kit

MODES = {"By kind (Pictures, Music, Documents ...)": "kind", "By file type (PNG, PDF, MP3 ...)": "ext",
         "By month (2026-11 ...)": "month"}


def main():
    root = kit.window("File Organizer", "900x620")
    kit.header(root, "File Organizer", "Pick a folder and Nyvorra sorts the files in it into folders. You see "
                                       "everything before it moves, nothing is deleted, and Undo puts it all back.")
    state = {"folder": Path.home() / "Downloads", "plan": []}

    top = ttk.Frame(root, padding=(18, 4))
    top.pack(fill="x")
    folder_text = tk.StringVar(value=str(state["folder"]))
    ttk.Label(top, textvariable=folder_text, style="Soft.TLabel").pack(side="left", fill="x", expand=True)
    kit.button(top, "Choose folder", lambda: choose()).pack(side="right")

    opts = ttk.Frame(root, padding=(18, 6))
    opts.pack(fill="x")
    how = tk.StringVar(value=list(MODES)[0])
    box = ttk.Combobox(opts, textvariable=how, values=list(MODES), state="readonly", width=40)
    box.pack(side="left")
    deep = tk.BooleanVar(value=False)
    ttk.Checkbutton(opts, text="Include folders inside it", variable=deep, command=lambda: refresh()).pack(
        side="left", padx=14)
    box.bind("<<ComboboxSelected>>", lambda e: refresh())

    summary = tk.StringVar(value="")
    ttk.Label(root, textvariable=summary, padding=(18, 4)).pack(fill="x")
    tv = kit.table(root, ["File", "Kind", "Size", "Goes to"], [300, 110, 90, 320])

    row = ttk.Frame(root, padding=(18, 8, 18, 16))
    row.pack(fill="x")
    status = tk.StringVar(value="")
    ttk.Label(row, textvariable=status, style="Soft.TLabel").pack(side="left")
    go = kit.button(row, "Organize", lambda: organize(), primary=True)
    go.pack(side="right")
    undo = kit.button(row, "Undo", lambda: undo_it())
    undo.pack(side="right", padx=8)
    kit.button(row, "Find duplicates", lambda: duplicates()).pack(side="right")
    kit.button(row, "Open folder", lambda: kit.open_path(state["folder"])).pack(side="right", padx=8)

    def make_plan():
        folder = state["folder"]
        files = kit.list_files(folder, recursive=deep.get())
        mode = MODES[how.get()]
        if mode == "ext":
            return files, kit.plan_by_extension(folder, files)
        if mode == "month":
            return files, kit.plan_by_date(folder, files)
        return files, kit.plan_by_kind(folder, files)

    def refresh():
        kit.clear(tv)
        files, plan = make_plan()
        state["plan"] = plan
        counts = {}
        for f in files:
            counts[kit.kind_of(f)] = counts.get(kit.kind_of(f), 0) + 1
        for src, dst in plan[:2000]:
            info = kit.file_info(src)
            tv.insert("", "end", values=(info["name"], info["kind"], info["size_text"], dst.parent.name))
        parts = ", ".join(f"{n} {k.lower()}" for k, n in sorted(counts.items(), key=lambda x: -x[1]))
        summary.set(f"{len(files)} files" + (f": {parts}" if parts else "") + f". {len(plan)} will move.")
        go.state(["!disabled"] if plan else ["disabled"])
        undo.state(["!disabled"] if kit.can_undo() else ["disabled"])

    def choose():
        p = kit.pick_folder("Pick the folder to organize", state["folder"])
        if p:
            state["folder"] = p
            folder_text.set(str(p))
            refresh()

    def organize():
        if kit.preview(root, state["plan"]):
            n = kit.apply_moves(state["plan"], f"Organized {state['folder'].name}")
            status.set(f"Moved {n} files. Press Undo to put them back.")
            refresh()

    def undo_it():
        n = kit.undo_last()
        status.set(f"Put back {n} files." if n else "Nothing to undo.")
        refresh()

    def duplicates():
        groups = kit.find_duplicates(kit.list_files(state["folder"], recursive=deep.get()))
        if not groups:
            kit.info("No duplicate files here.", "All unique")
            return
        extra = [f for g in groups for f in g[1:]]
        size = sum(f.stat().st_size for f in extra)
        if kit.ask(f"Found {len(extra)} extra copies ({kit.human_size(size)}). Move them into the "
                   f"\"{kit.REMOVED_FOLDER}\" folder? You can undo this.", "Duplicates"):
            n = kit.remove_files(extra, "Moved duplicate copies")
            status.set(f"Moved {n} duplicate copies out of the way.")
            refresh()

    refresh()
    root.mainloop()


if __name__ == "__main__":
    main()
