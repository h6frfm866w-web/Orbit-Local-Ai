"""
Nyvorra's Roblox game builder.

Instead of asking the AI for a whole game in one go (small models lose track and stop following
the format), Nyvorra:
  1. asks for a plan: which scripts the game needs and what each one does,
  2. writes the scripts one at a time,
  3. checks each one with the real Luau compiler and sends errors back to be fixed,
  4. packs everything, plus the OrbitKit helper library, into a place file.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

LOCATIONS = ["ServerScriptService", "ReplicatedStorage", "StarterPlayerScripts", "StarterCharacterScripts",
             "StarterGui", "Workspace"]
KINDS = ["Script", "LocalScript", "ModuleScript"]

KIT_API = """OrbitKit is already in the game. Use it from server Scripts (it saves a lot of code):
  local Kit = require(game:GetService("ReplicatedStorage"):WaitForChild("OrbitKit"))
Whole world (call this FIRST in WorldBuilder; it makes the ground, hills, sky, light and scenery):
  Kit.world({theme = "grass"|"forest"|"city"|"desert"|"snow"|"island"|"lava"|"space", size = 800})
      -> keeps a free area in the middle (radius = 35% of size) for your game. Ground top is y = 0.
  Kit.track({Vector3, Vector3, ...}, {width = 30, closed = true, dirt = false})  -> race/rally road through points
  Kit.rock(position, size?)   Kit.pine(position, height?, snowy?)   Kit.cactus(position)
Building (all parts are anchored unless you say anchored = false):
  Kit.part({size=Vector3, position=Vector3 or cframe=CFrame, color=Color3, material=Enum.Material.X,
            name="Name", parent=model, shape="Block"|"Ball"|"Cylinder"|"Wedge", canCollide=true,
            transparency=0, anchored=true})                 -> BasePart
  Kit.model(name, parent?) -> Model          Kit.folder(name, parent?) -> Folder
  Kit.road(fromVector3, toVector3, width?, parent?)  -> flat road with a centre line (y = ground height)
  Kit.ramp(positionVector3, sizeVector3?, angleDegrees?, color?, parent?)
  Kit.building(positionOnGround, sizeVector3?, color?, parent?) -> Model with windows
  Kit.tree(positionOnGround, parent?)        Kit.spawn(positionOnGround, parent?) -> SpawnLocation
Players and stats (leaderboard):
  Kit.setupStats({Coins = 0, Wins = 0}, true)   -- call once; true = save between visits
  Kit.addStat(player, "Coins", 5)   Kit.setStat(player, "Wins", 0)   Kit.getStat(player, "Coins") -> number
Gameplay:
  Kit.onTouch(part, function(player, character, humanoid) ... end, cooldownSeconds?)
  Kit.coin(position, value?, respawnSeconds?, parent?)   -- touch gives Coins
  Kit.killBrick(part)                                    -- touching it kills (lava)
  Kit.checkpoint(positionOnGround, stageNumber, parent?) -- obby checkpoints; stage 1 is the start
  Kit.teleportPad(fromPosition, toPosition, parent?)
  Kit.mover(anchoredPart, offsetVector3, seconds?)       -- moves back and forth forever
  Kit.spin(anchoredPart, degreesPerSecond?)
  Kit.car(CFrame, Color3?, {name="Car", maxSpeed=70, parent=model}) -> drivable car Model
      (players sit in it and drive with WASD/arrows or the phone thumbstick; driving is already handled)
On-screen text (already handled on the client by OrbitKit):
  Kit.notify(player or nil for everyone, "Text", seconds?)   -- big message at the top
  Kit.hud(player or nil, "Key", "Text")                      -- small line in the top-left list ("" removes it)"""

RULES = """Roblox rules you always follow (each one prevents an error Studio would show in red):
- Property values must have the right type: Size/Position = Vector3, CFrame = CFrame, Color = Color3,
  Anchored/CanCollide = true/false, Transparency = number. Kit.car and Model:PivotTo take a CFrame, not a Vector3.
- Only use properties and methods that really exist in Roblox. Models have no Position/Size; use :PivotTo.
- Things made by other scripts may not exist yet: get them with :WaitForChild("Name"). Check the result of
  :FindFirstChild(...) for nil before using it.
- Use game:GetService("Players") etc. Use task.wait, task.spawn, task.delay (never wait(), spawn(), delay()).
- The Baseplate's top is at y = 0. Build the map in code; positions are in studs.
- The server decides money, damage, points, wins. Clients only send requests through RemoteEvents.
- Create RemoteEvents in a server Script (parent them to ReplicatedStorage); LocalScripts use
  ReplicatedStorage:WaitForChild("Name").
- Players.LocalPlayer only exists in LocalScripts. DataStoreService only works in server Scripts.
- Build UI in LocalScripts with Instance.new("ScreenGui") parented to player:WaitForChild("PlayerGui").
- Use Players.PlayerAdded and also loop over Players:GetPlayers() for players already in the game.
- Wrap DataStore calls in pcall.
- Never leave anything out: no "...", no "rest of the code", no placeholders."""

PLAN_SYSTEM = """You are the lead designer of a Roblox game being built in Roblox Studio.
Turn the player's request into a short plan of scripts. A separate step writes each script.

""" + KIT_API + """

Planning rules:
- Use 1 to 6 scripts. Fewer, bigger scripts are better than many tiny ones.
- Usually start with a Script "WorldBuilder" in ServerScriptService that builds the whole map with OrbitKit
  (and spawns cars, coins, checkpoints...).
- Put game rules (rounds, timers, scoring, races) in their own server Script.
- Only add a LocalScript for UI or input that OrbitKit doesn't already cover.
- Don't plan scripts for OrbitKit itself, it's already there.
- In "job", describe exactly what the script must do: sizes, positions, colors, numbers, names of
  RemoteEvents, what other scripts it talks to. Be specific; the writer only sees your job text.
- The map must look good and full: WorldBuilder starts with Kit.world (pick the theme that fits the game:
  desert or forest for rally, city for driving, island for adventure, lava for an obby, space for space games),
  then builds the game in the middle: tracks with Kit.track, ramps, checkpoints, coins, buildings, spawns.
- If the player pastes lines starting with "Roblox Studio errors:", plan a rewrite of exactly the scripts
  named in those lines (keep their names) and copy the error lines into each job, saying "fix these errors".
- If the player only asks a question (not for a game or a change), set "scripts" to [] and answer in "reply".
Reply with JSON only."""

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "how_to_play": {"type": "string"},
        "reply": {"type": "string"},
        "scripts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "type": {"type": "string", "enum": KINDS},
                    "location": {"type": "string", "enum": LOCATIONS},
                    "job": {"type": "string"},
                },
                "required": ["name", "type", "location", "job"],
            },
        },
    },
    "required": ["title", "summary", "scripts"],
}

SCRIPT_SYSTEM = """You are an expert Roblox Luau programmer. You write one complete, working script at a time.

""" + KIT_API + """

""" + RULES + """

Reply with ONLY the finished script inside one ```lua code block. No explanation."""

FIX_SYSTEM = """You fix Roblox Luau scripts. Reply with ONLY the complete fixed script inside one ```lua code block.
Keep everything that already works. Never shorten the script or leave parts out.""" + "\n\n" + RULES


def plan_messages(request: str, existing: list[dict], date: str) -> list[dict]:
    if existing:
        listing = "\n".join(f"- {s['name']} ({s['kind']} in {s['parent']}): {first_comment(s['src'])}"
                            for s in existing)
        user = (f"The game already has these scripts:\n{listing}\n\n"
                f"The player asks: {request}\n\n"
                "Plan only the scripts that must be created or rewritten for this. "
                "Keep the same names for scripts you rewrite.")
    else:
        user = f"The player asks for this Roblox game: {request}"
    return [{"role": "system", "content": PLAN_SYSTEM + f"\nToday is {date}."}, {"role": "user", "content": user}]


def script_messages(plan: dict, item: dict, written: dict[str, dict], current: dict | None) -> list[dict]:
    lines = [f"Game: {plan.get('title', 'Roblox game')} - {plan.get('summary', '')}", "", "All scripts in this game:"]
    for s in plan.get("scripts", []):
        lines.append(f"- {s['name']} ({s['type']} in {s['location']}): {s['job']}")
    for name, w in written.items():
        if w["kind"] == "ModuleScript" and name != item["name"]:
            lines += ["", f"Already written ModuleScript {name} (in {w['parent']}):", "```lua", w["src"], "```"]
    if current:
        lines += ["", f"The current version of {item['name']} (rewrite it with the change):", "```lua",
                  current["src"], "```"]
    lines += ["", f"Write the {item['type']} \"{item['name']}\" that goes in {item['location']}.",
              f"Its job: {item['job']}",
              "Reply with only the complete script in one ```lua code block."]
    return [{"role": "system", "content": SCRIPT_SYSTEM}, {"role": "user", "content": "\n".join(lines)}]


def fix_messages(item: dict, code: str, problem: str) -> list[dict]:
    user = (f"This {item['type']} \"{item['name']}\" (in {item['location']}) has a problem:\n{problem}\n\n"
            f"Its job: {item['job']}\n\n```lua\n{code}\n```\n\nSend the complete fixed script.")
    return [{"role": "system", "content": FIX_SYSTEM}, {"role": "user", "content": user}]


# --------------------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------------------
FENCE = re.compile(r"```[ \t]*([\w+-]*)[ \t]*\n(.*?)(?:```|\Z)", re.S)
HEADER = re.compile(r"^\s*--\s*@?script\s+(Script|LocalScript|ModuleScript)\s+([A-Za-z]+)\s*[/.]\s*([\w .-]+?)\s*$",
                    re.I | re.M)


def first_comment(src: str) -> str:
    for ln in src.splitlines()[:5]:
        ln = ln.strip()
        if ln.startswith("--") and len(ln) > 4:
            return ln.lstrip("-").strip()[:140]
    return "(no description)"


def extract_code(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    blocks = [(lang.lower(), body) for lang, body in FENCE.findall(text)]
    lua = [b for lang, b in blocks if lang in ("lua", "luau", "")]
    code = max(lua, key=len) if lua else (max((b for _, b in blocks), key=len) if blocks else text)
    lines = code.strip("\n").splitlines()
    if lines and HEADER.match(lines[0]):
        lines = lines[1:]
    return "\n".join(lines).strip("\n") + "\n"


def parse_plan(text: str) -> dict | None:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        plan = json.loads(m.group(0))
    except Exception:
        return None
    if not isinstance(plan, dict):
        return None
    clean, seen = [], set()
    for s in plan.get("scripts") or []:
        if not isinstance(s, dict) or not s.get("name"):
            continue
        name = re.sub(r"[^\w]", "", str(s["name"]))[:40] or "Script"
        kind = s.get("type") if s.get("type") in KINDS else "Script"
        loc = s.get("location") if s.get("location") in LOCATIONS else (
            "StarterPlayerScripts" if kind == "LocalScript" else
            "ReplicatedStorage" if kind == "ModuleScript" else "ServerScriptService")
        if kind == "LocalScript" and loc in ("ServerScriptService", "ReplicatedStorage", "Workspace"):
            loc = "StarterPlayerScripts"
        if kind == "Script" and loc in ("StarterPlayerScripts", "StarterGui", "StarterCharacterScripts"):
            loc = "ServerScriptService"
        if name.lower().startswith("orbitkit") or name in seen:
            continue
        seen.add(name)
        clean.append({"name": name, "type": kind, "location": loc, "job": str(s.get("job", ""))[:1500]})
    plan["scripts"] = clean[:6]
    plan["title"] = str(plan.get("title") or "Roblox game")[:80]
    plan["summary"] = str(plan.get("summary") or "")[:600]
    return plan


def parse_existing(messages: list[dict]) -> dict[str, dict]:
    """Scripts already made earlier in the chat (latest version of each wins)."""
    out: dict[str, dict] = {}
    for m in messages:
        if m.get("role") != "assistant":
            continue
        for lang, body in FENCE.findall(m.get("content") or ""):
            if lang.lower() not in ("lua", "luau", ""):
                continue
            lines = body.strip("\n").splitlines()
            h = HEADER.match(lines[0]) if lines else None
            if not h:
                continue
            kind = {"script": "Script", "localscript": "LocalScript", "modulescript": "ModuleScript"}[h.group(1).lower()]
            out[h.group(3).strip()] = {"name": h.group(3).strip(), "kind": kind, "parent": h.group(2),
                                       "src": "\n".join(lines[1:]).strip("\n") + "\n"}
    return out


# --------------------------------------------------------------------------------------
# Checking
# --------------------------------------------------------------------------------------
_compiler_ok: dict[str, bool] = {}
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _run_compiler(compiler: str, code: str) -> tuple[int, str]:
    fd, path = tempfile.mkstemp(suffix=".luau")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code)
        r = subprocess.run([compiler, "--null", path], capture_output=True, text=True, timeout=20,
                           creationflags=NO_WINDOW)
        return r.returncode, (r.stdout + r.stderr).replace(path, "script")
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def _compiler_works(compiler: str) -> bool:
    try:
        good, _ = _run_compiler(compiler, "local x = 1\nprint(x)\n")
        bad, out = _run_compiler(compiler, "local x = (\n")
        return good == 0 and bad != 0 and "SyntaxError" in out
    except Exception:
        return False


def _borrow_runtime(compiler: str) -> None:
    """luau-compile.exe needs the Microsoft C++ runtime. Python and PyTorch carry copies; borrow them."""
    import sys
    dest = Path(compiler).parent
    want = ["msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"]
    places = [Path(sys.base_prefix), Path(sys.prefix), Path(sys.prefix) / "Lib" / "site-packages" / "torch" / "lib"]
    for name in want:
        if (dest / name).exists():
            continue
        for d in places:
            src = d / name
            if src.exists():
                try:
                    import shutil
                    shutil.copy2(src, dest / name)
                except OSError:
                    pass
                break


def luau_compiler(root: Path) -> str | None:
    """The Luau compiler if it's there and actually runs on this PC."""
    env = os.environ.get("ORBIT_LUAU_COMPILE")
    for c in (env, root / "runtime" / "luau" / "luau-compile.exe", root / "runtime" / "luau" / "luau-compile"):
        if not c or not Path(c).is_file():
            continue
        c = str(c)
        if c not in _compiler_ok:
            ok = _compiler_works(c)
            if not ok and os.name == "nt":
                _borrow_runtime(c)
                ok = _compiler_works(c)
            _compiler_ok[c] = ok
        if _compiler_ok[c]:
            return c
    return None


def check_script(code: str, kind: str, compiler: str | None, item: dict | None = None,
                 others: list[dict] | None = None, kit_dir: Path | None = None,
                 checker: tuple[str, str] | None = None) -> str | None:
    """Returns a problem description, or None when the script looks fine."""
    problems = []
    if compiler:
        try:
            rc, msg = _run_compiler(compiler, code)
            if rc != 0:
                errs = [ln.strip() for ln in msg.splitlines() if "Error" in ln and "script(" in ln]
                problems += errs[:4]
        except Exception:
            pass
    body = re.sub(r"--\[\[.*?\]\]|--[^\n]*", "", code, flags=re.S)
    if kind == "Script" and re.search(r"\bLocalPlayer\b", body):
        problems.append("Players.LocalPlayer is nil in a server Script. Do player things inside "
                        "Players.PlayerAdded instead, or move client code to a LocalScript.")
    if kind == "LocalScript" and re.search(r"DataStoreService|ServerStorage|ServerScriptService", body):
        problems.append("LocalScripts can't use DataStoreService, ServerStorage or ServerScriptService. "
                        "Ask the server through a RemoteEvent instead.")
    if re.search(r"^\s*(\.\.\.\s*$|--\s*\.\.\.|--.*\brest of (the |your )?(code|script)|--.*\b(TODO|add .* here)\b)",
                 code, re.M | re.I):
        problems.append("The script has a placeholder instead of real code. Write all of it.")
    if len(body.strip()) < 8:
        problems.append("The script is empty.")
    if not problems and checker and item and kit_dir:
        problems += type_check({"name": item["name"], "kind": kind, "parent": item["location"], "src": code},
                               others or [], kit_dir, checker)
    return "\n".join(problems) if problems else None


# --------------------------------------------------------------------------------------
# Type checking with Roblox's real API (catches the errors Studio would show in red)
# --------------------------------------------------------------------------------------
LSP_BASE = "https://github.com/JohnnyMorganz/luau-lsp/releases/latest/download/"
LSP_ZIP = "luau-lsp-win64.zip" if os.name == "nt" else (
    "luau-lsp-macos.zip" if __import__("sys").platform == "darwin" else "luau-lsp-linux-x86_64.zip")
DEFS_URL = "https://raw.githubusercontent.com/JohnnyMorganz/luau-lsp/main/scripts/globalTypes.None.d.luau"
_lsp_ok: dict[str, bool] = {}


def type_checker(root: Path) -> tuple[str, str] | None:
    """(luau-lsp program, Roblox API definitions) if they're here and work on this computer."""
    d = root / "runtime" / "luau-lsp"
    exe = os.environ.get("ORBIT_LUAU_LSP") or str(d / ("luau-lsp.exe" if os.name == "nt" else "luau-lsp"))
    defs = os.environ.get("ORBIT_LUAU_DEFS") or str(d / "roblox.d.luau")
    if not (Path(exe).is_file() and Path(defs).is_file()):
        return None
    if exe not in _lsp_ok:
        def works():
            try:
                return subprocess.run([exe, "--version"], capture_output=True, timeout=30,
                                      creationflags=NO_WINDOW).returncode == 0
            except Exception:
                return False
        ok = works()
        if not ok and os.name == "nt":
            _borrow_runtime(exe)
            ok = works()
        _lsp_ok[exe] = ok
    return (exe, defs) if _lsp_ok[exe] else None


def download_type_checker(root: Path) -> tuple[str, str] | None:
    """Gets luau-lsp (about 5 MB) and Roblox's API list (about 1 MB) the first time Roblox games are made."""
    import io
    import zipfile
    import httpx
    d = root / "runtime" / "luau-lsp"
    d.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(30, read=120)) as cl:
        z = zipfile.ZipFile(io.BytesIO(cl.get(LSP_BASE + LSP_ZIP).raise_for_status().content))
        name = next(n for n in z.namelist() if Path(n).name in ("luau-lsp", "luau-lsp.exe"))
        exe = d / Path(name).name
        exe.write_bytes(z.read(name))
        if os.name != "nt":
            os.chmod(exe, 0o755)
        (d / "roblox.d.luau").write_bytes(cl.get(DEFS_URL).raise_for_status().content)
    _lsp_ok.pop(str(exe), None)
    return type_checker(root)


_PARENT_PATH = {
    "ServerScriptService": ["ServerScriptService"], "ReplicatedStorage": ["ReplicatedStorage"],
    "Workspace": ["Workspace"], "StarterGui": ["StarterGui"], "ServerStorage": ["ServerStorage"],
    "StarterPlayerScripts": ["StarterPlayer", "StarterPlayerScripts"],
    "StarterCharacterScripts": ["StarterPlayer", "StarterCharacterScripts"],
}
_CLASS = {"ServerScriptService": "ServerScriptService", "ReplicatedStorage": "ReplicatedStorage",
          "Workspace": "Workspace", "StarterGui": "StarterGui", "ServerStorage": "ServerStorage",
          "StarterPlayer": "StarterPlayer", "StarterPlayerScripts": "StarterPlayerScripts",
          "StarterCharacterScripts": "StarterCharacterScripts"}
_LINE = re.compile(r"^(?P<file>.+?\.luau)(?: \[[^\]]*\])?:(?P<line>\d+):(?P<c1>\d+)-(?P<c2>\d+): \(\w+\) "
                   r"(?P<kind>\w+): (?P<msg>.*)$")


def _keep(msg: str, src_line: str, c1: int, c2: int) -> str | None:
    """Only real errors Studio would stop on. Returns the message to show, or None to ignore it."""
    if any(x in msg for x in ("consider adding a type annotation", "could be nil", "Unknown require",
                              "Unknown type", "*error-type*", "is deprecated")):
        return None
    m = re.match(r"Key '(\w+)' not found in (?:external type|class) '(\w+)'", msg)
    if m:
        key, cls = m.groups()
        if cls in ("Instance", "PVInstance", "GuiObject", "GuiBase2d", "GuiBase", "LuaSourceContainer"):
            return None                       # too general to be sure (often a child found at run time)
        after = src_line[c2:].lstrip() if c2 <= len(src_line) else ""
        is_call = re.search(rf":\s*{key}\s*\(", src_line[max(0, c1 - 1):]) is not None
        is_set = after.startswith("=") and not after.startswith("==")
        if not (is_call or is_set):
            return None                       # reading a child by name is fine
        return (f"{cls} has no {'method' if is_call else 'property'} called {key}. Studio stops the script "
                f"with an error here.")
    m = re.match(r"Key '(\w+)' not found in table '(\w+)'", msg)
    if m:
        if m.group(2) in ("Kit", "OrbitKit"):
            return f"OrbitKit has no Kit.{m.group(1)}. Only use the Kit functions in the OrbitKit list."
        return None
    if msg.startswith("Unknown global"):
        g = re.search(r"'(\w+)'", msg)
        return f"'{g.group(1) if g else '?'}' isn't defined anywhere (a typo, or used before it's made)."
    if msg.startswith("Argument count mismatch"):
        return msg
    m = re.match(r"Expected this to be '([^']+)', but got '([^']+)'", msg)
    if m:
        want, got = m.groups()
        if any(x in want + got for x in ("any", "unknown", "never", "{", "(")) or got == "nil":
            return None
        return f"Expected {want} here, but this is {got}. Studio would stop with an error."
    if msg.startswith("Cannot call a value of type") or msg.startswith("Cannot call non-function"):
        return msg
    return None


def type_check(target: dict, others: list[dict], kit_dir: Path, checker: tuple[str, str]) -> list[str]:
    """Checks one script against Roblox's API and OrbitKit (and the game's other scripts)."""
    import json as _json
    exe, defs = checker
    tmp = Path(tempfile.mkdtemp(prefix="orbit-luau-"))
    try:
        tree: dict = {"name": "Game", "className": "DataModel", "children": []}

        def node(path: list[str]) -> dict:
            cur = tree
            for name in path:
                nxt = next((c for c in cur["children"] if c["name"] == name), None)
                if nxt is None:
                    nxt = {"name": name, "className": _CLASS.get(name, "Folder"), "children": []}
                    cur["children"].append(nxt)
                cur = nxt
            return cur
        ws = node(["Workspace"])
        ws["children"] += [{"name": "Baseplate", "className": "Part", "children": []},
                           {"name": "SpawnLocation", "className": "SpawnLocation", "children": []}]
        files = {}
        allscripts = kit_sources(kit_dir) + [o for o in others if o["name"] != target["name"]] + [
            {"name": target["name"], "kind": target["kind"], "parent": target["parent"], "src": target["src"]}]
        for i, sc in enumerate(allscripts):
            ext = {"Script": ".server.luau", "LocalScript": ".client.luau"}.get(sc["kind"], ".luau")
            fn = f"s{i}{ext}"
            body = sc["src"]
            if sc is allscripts[-1] and not body.lstrip().startswith("--!strict"):
                body = "--!strict\n" + body          # strict only for the script being checked
            (tmp / fn).write_text(body, encoding="utf-8")
            node(_PARENT_PATH.get(sc["parent"], ["ServerScriptService"]))["children"].append(
                {"name": sc["name"], "className": sc["kind"], "filePaths": [fn], "children": []})
            files[fn] = sc
        (tmp / "sourcemap.json").write_text(_json.dumps(tree), encoding="utf-8")
        tfile = f"s{len(allscripts) - 1}" + {"Script": ".server.luau", "LocalScript": ".client.luau"}.get(
            target["kind"], ".luau")
        added = 0 if target["src"].lstrip().startswith("--!strict") else 1
        r = subprocess.run([exe, "analyze", "--sourcemap=sourcemap.json", f"--definitions=@roblox={defs}",
                            "--formatter=plain", tfile], cwd=str(tmp), capture_output=True, text=True,
                           timeout=90, creationflags=NO_WINDOW)
        lines = (target["src"]).split("\n")
        out = []
        for ln in ((r.stdout or "") + "\n" + (r.stderr or "")).splitlines():
            m = _LINE.match(ln.strip())
            if not m or not m.group("file").endswith(tfile) or m.group("kind") != "TypeError":
                continue
            n = int(m.group("line")) - added
            src_line = lines[n - 1] if 1 <= n <= len(lines) else ""
            keep = _keep(m.group("msg"), src_line, int(m.group("c1")) - (0 if n != 1 else 0), int(m.group("c2")))
            if keep:
                item = f"line {n}: {keep}  ({src_line.strip()[:90]})"
                if item not in out:
                    out.append(item)
        return out[:8]
    except Exception:
        return []                                     # the checker is a helper; never block a build on it
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def kit_sources(kit_dir: Path) -> list[dict]:
    files = [("OrbitKit", "ModuleScript", "ReplicatedStorage", "OrbitKit.luau"),
             ("OrbitKitServer", "Script", "ServerScriptService", "OrbitKitServer.server.luau"),
             ("OrbitKitClient", "LocalScript", "StarterPlayerScripts", "OrbitKitClient.client.luau")]
    out = []
    for name, kind, parent, fn in files:
        p = kit_dir / fn
        if p.exists():
            out.append({"name": name, "kind": kind, "parent": parent, "src": p.read_text(encoding="utf-8")})
    return out
