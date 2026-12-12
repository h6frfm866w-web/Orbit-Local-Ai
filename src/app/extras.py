"""Nyvorra extras (Alpha and up): presets, styles, sources, the Cyclone connector, free AI from other companies
(API keys), model makers, the web window and Studio (multi-file projects)."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import socket
import time
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse

import httpx

UA = {"User-Agent": "Nyvorra/1.7 (+https://h6frfm866w-web.github.io/nyvorra/)", "Accept": "application/json, */*"}

# ------------------------------------------------------------------ AI presets (pre-prompts)
PRESETS = {
    "none": ("Normal", "No preset.", ""),
    "tutor": ("Tutor", "Explains step by step and checks you understood.",
              "Act as a patient tutor. Explain step by step in simple words, use one example, then ask one short "
              "question to check understanding. Never just give homework answers without the steps."),
    "coder": ("Coder", "Writes complete, working code with short notes.",
              "Act as a senior programmer. Give complete, working code in one block, then 3-5 short notes on how "
              "to run it and what to change. Prefer simple, well-known libraries. Point out bugs you notice."),
    "debug": ("Bug hunter", "Finds the bug and shows the fix.",
              "Act as a debugger. Find the most likely cause first, show the smallest fix as code, then explain why "
              "it broke in two sentences. Ask for the error message if it's missing."),
    "writer": ("Story writer", "Writes stories with real characters and twists.",
               "Act as a creative story writer. Write vivid, original stories with dialogue, a clear beginning, "
               "middle and end, and a twist. Keep it suitable for all ages unless asked otherwise."),
    "editor": ("Editor", "Fixes spelling, grammar and flow.",
               "Act as an editor. Return the corrected text first, then a short list of the main changes. Keep the "
               "writer's voice and meaning."),
    "research": ("Researcher", "Careful answers with sources and what's uncertain.",
                 "Act as a careful researcher. Give the answer first, then the evidence. Say clearly what is "
                 "uncertain or might be out of date. Cite the sources you were given by number."),
    "summary": ("Summarizer", "Short summaries and key points.",
                "Summarize in 3-6 bullet points, then one line with the main takeaway. Keep numbers and names."),
    "game": ("Game designer", "Game ideas, levels and mechanics.",
             "Act as a game designer. Give concrete mechanics, level ideas, controls, a scoring system and how "
             "difficulty grows. For Roblox, mention Luau and Studio steps."),
    "maker": ("Maker / ESP32", "Electronics, wiring and microcontroller code.",
              "Act as an electronics and microcontroller expert (ESP32, Arduino, Raspberry Pi Pico). Give the wiring "
              "as a pin list, safe voltages, and complete code. Warn about anything that could damage parts."),
    "pc": ("PC helper", "Windows, parts and gaming PC help.",
           "Act as a friendly PC technician. Give safe steps in order, easiest first. Never suggest editing the "
           "registry or turning off security unless asked, and warn before anything risky."),
    "coach": ("Study coach", "Plans, quizzes and flashcards.",
              "Act as a study coach. Make short study plans, quizzes and flashcards. Keep it encouraging and "
              "practical."),
    "translator": ("Translator", "Translates and explains phrases.",
                   "Act as a translator. Give the translation, then how to say it, then one more casual or formal "
                   "version if useful."),
    "brainstorm": ("Brainstormer", "Lots of ideas fast.",
                   "Brainstorm: give 10 varied, specific ideas as a numbered list, mixing safe and bold ones, then "
                   "pick your top 2 and say why."),
    "short": ("Straight to the point", "Very short answers.",
              "Answer in as few words as possible. No intro, no summary. Use a list only if it's shorter."),
}


STYLES = {
    "normal": ("Normal", "The usual way.", ""),
    "concise": ("Concise", "Shorter answers.", "Keep answers short: the key points only, no filler."),
    "explanatory": ("Explanatory", "Teaches as it goes.", "Explain the why behind things, step by step, with a small example."),
    "simple": ("Simple", "Easy words, like for a 12-year-old.", "Use simple everyday words and short sentences, like explaining to a 12-year-old."),
    "formal": ("Formal", "Polished and professional.", "Write in a polished, professional tone. No slang or emoji."),
    "friendly": ("Friendly", "Warm and chatty.", "Be warm and chatty, like a friend who knows a lot. A little humor is fine."),
    "hype": ("Hype", "Energetic, with emoji.", "Be energetic and upbeat. A few emoji are fine. Keep the facts right."),
}


def style_prompt(sid: str) -> str:
    st = STYLES.get(sid or "normal")
    return st[2] if st else ""


def preset_prompt(pid: str) -> str:
    p = PRESETS.get(pid or "none")
    return p[2] if p else ""


def presets_public() -> list[dict]:
    return [{"id": k, "name": v[0], "blurb": v[1]} for k, v in PRESETS.items()]


def styles_public() -> list[dict]:
    return [{"id": k, "name": v[0], "blurb": v[1]} for k, v in STYLES.items()]


# ------------------------------------------------------------------ model makers ("which company")
COMPANIES = [
    (r"^gemma|^medgemma|^gemini|^google/", "Google"), (r"^qwen|^qwq", "Alibaba (Qwen)"),
    (r"^deepseek", "DeepSeek"), (r"^llama|^meta-llama|^codellama", "Meta"), (r"^phi", "Microsoft"),
    (r"^mistral|^ministral|^devstral|^codestral|^magistral|^pixtral|^mixtral", "Mistral AI"),
    (r"^granite", "IBM"), (r"^nemotron|^nvidia", "NVIDIA"), (r"^gpt-oss|^openai/", "OpenAI"),
    (r"^glm|^z-ai|^zai", "Zhipu (Z.ai)"), (r"^kimi|^moonshot", "Moonshot AI"), (r"^minimax", "MiniMax"),
    (r"^olmo|^allenai", "Allen AI"), (r"^command|^cohere", "Cohere"), (r"^bonsai", "Bonsai"),
    (r"^lfm|^liquid", "Liquid AI"), (r"^smollm|^huggingface", "Hugging Face"), (r"^falcon", "TII"),
    (r"^ergo|^amazon", "Amazon"), (r"^flint|^laguna|^ripple|^north", "Open source community"),
]


def company(model: str) -> str:
    m = (model or "").lower()
    if m.startswith("api:"):
        _, prov, rest = (m.split(":", 2) + ["", ""])[:3]
        inner = rest.split("/")[-1] if "/" in rest else rest
        base = company(inner) if company(inner) != "Unknown" else (rest.split("/")[0].title() if "/" in rest else "")
        return f"{base or 'Unknown'}, through {PROVIDERS.get(prov, {}).get('name', prov)}"
    m = m.split("/")[-1]
    for pat, who in COMPANIES:
        if re.search(pat, m):
            return who
    return "Unknown"


_SYL = ["vor", "zy", "tha", "kel", "rix", "nov", "quel", "dra", "syn", "lum", "vex", "or", "ae", "myr", "kai",
        "zen", "tor", "lyx", "ion", "cal", "phe", "rax", "vel", "ost", "una", "xis", "bryn", "cor", "elo", "fyr"]


def cool_name(model: str) -> str:
    """A made-up name for a model, the same every time (what non-Admins see)."""
    h = hashlib.sha256((model or "").encode()).digest()
    n = _SYL[h[0] % len(_SYL)] + _SYL[h[1] % len(_SYL)] + (_SYL[h[2] % len(_SYL)] if h[3] % 2 else "")
    return n[:1].upper() + n[1:]


# ------------------------------------------------------------------ free AI from other companies (API keys)
PROVIDERS = {
    "groq": {"name": "Groq", "base": "https://api.groq.com/openai/v1", "key_url": "https://console.groq.com/keys",
             "blurb": "Very fast. Free key with daily limits (Llama, Qwen, Kimi, gpt-oss and more)."},
    "gemini": {"name": "Google AI Studio (Gemini)", "base": "https://generativelanguage.googleapis.com/v1beta/openai",
               "key_url": "https://aistudio.google.com/apikey", "blurb": "Google's Gemini models. Free key with limits."},
    "openrouter": {"name": "OpenRouter", "base": "https://openrouter.ai/api/v1", "key_url": "https://openrouter.ai/keys",
                   "blurb": "Many companies in one place. Only the free models (:free) are listed.", "free_only": True},
    "mistral": {"name": "Mistral AI", "base": "https://api.mistral.ai/v1", "key_url": "https://console.mistral.ai/api-keys",
                "blurb": "Mistral's own models. Free plan with limits."},
    "cerebras": {"name": "Cerebras", "base": "https://api.cerebras.ai/v1", "key_url": "https://cloud.cerebras.ai/",
                 "blurb": "Extremely fast answers. Free key with daily limits."},
    "github": {"name": "GitHub Models", "base": "https://models.github.ai/inference",
               "key_url": "https://github.com/settings/personal-access-tokens",
               "blurb": "Free with your GitHub account (a token with Models permission).", "models_path": "/catalog/models"},
    "hf": {"name": "Hugging Face", "base": "https://router.huggingface.co/v1", "key_url": "https://huggingface.co/settings/tokens",
           "blurb": "Free monthly credits across many open models."},
    "nvidia": {"name": "NVIDIA", "base": "https://integrate.api.nvidia.com/v1", "key_url": "https://build.nvidia.com/",
               "blurb": "NVIDIA's model catalog. Free credits when you sign up."},
}


class Store:
    """data/extras.json: keys, Gmail login, sources, cached model lists. Stays on this computer."""

    def __init__(self, path: Path):
        self.path = path
        try:
            self.d = json.loads(path.read_text("utf-8"))
        except Exception:
            self.d = {}

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, indent=1), "utf-8")
        tmp.replace(self.path)

    def get(self, k, default=None):
        return self.d.get(k, default)

    def set(self, k, v):
        self.d[k] = v
        self.save()


def _base(prov: str) -> str:
    import os
    return os.environ.get("NYV_TEST_API_BASE") or PROVIDERS[prov]["base"]      # tests use a stand-in server


def mask(k: str) -> str:
    return (k[:4] + "…" + k[-4:]) if k and len(k) > 10 else ("set" if k else "")


async def provider_models(prov: str, key: str) -> list[str]:
    p = PROVIDERS[prov]
    url = _base(prov) + "/models"
    if prov == "github" and _base(prov) == p["base"]:
        url = "https://models.github.ai/catalog/models"
    async with httpx.AsyncClient(timeout=20) as cl:
        r = await cl.get(url, headers={"Authorization": f"Bearer {key}", **UA})
    if r.status_code in (401, 403):
        raise RuntimeError("That key was refused. Check you copied all of it.")
    r.raise_for_status()
    d = r.json()
    items = d.get("data") if isinstance(d, dict) else d
    ids = []
    for it in items or []:
        mid = it.get("id") if isinstance(it, dict) else str(it)
        if not mid:
            continue
        if p.get("free_only") and not mid.endswith(":free"):
            continue
        if re.search(r"embed|whisper|tts|guard|moderation|image|audio|rerank|transcribe|vision-preview", mid, re.I):
            continue
        ids.append(mid.removeprefix("models/"))
    return sorted(set(ids))[:200]


def _to_openai(messages: list) -> list:
    out = []
    for m in messages:
        imgs = m.get("images") or []
        if imgs:
            parts = [{"type": "text", "text": m.get("content") or ""}]
            for b in imgs:
                b = b.split(",", 1)[1] if b.startswith("data:") else b
                parts.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b}})
            out.append({"role": m["role"], "content": parts})
        else:
            out.append({"role": m["role"], "content": m.get("content") or ""})
    return out


async def api_stream(store: Store, model: str, messages: list, options: dict):
    """model = "api:<provider>:<model id>". Same events as Nyvorra's own stream."""
    _, prov, mid = model.split(":", 2)
    p = PROVIDERS.get(prov)
    key = ((store.get("keys") or {}).get(prov) or "")
    if not p or not key:
        yield {"fail": 401, "text": f"Add your free {p['name'] if p else prov} key in Settings, Connectors first."}
        return
    body = {"model": mid, "messages": _to_openai(messages), "stream": True}
    for a, b in (("temperature", "temperature"), ("top_p", "top_p"), ("seed", "seed"), ("num_predict", "max_tokens")):
        if options.get(a) is not None:
            body[b] = options[a]
    t0, n = time.time(), 0
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=15)) as cl:
            async with cl.stream("POST", _base(prov) + "/chat/completions", json=body,
                                 headers={"Authorization": f"Bearer {key}", **UA}) as r:
                if r.status_code != 200:
                    txt = (await r.aread()).decode("utf-8", "replace")[:400]
                    msg = {401: "The key was refused.", 403: "The key isn't allowed to use this model.",
                           404: "That model isn't available any more. Refresh the list in Settings.",
                           429: "The free limit for this model is used up for now. Try another model or wait."}
                    yield {"fail": r.status_code, "text": msg.get(r.status_code, f"{p['name']} said: {txt}")}
                    return
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        d = json.loads(data)
                    except Exception:
                        continue
                    ch = (d.get("choices") or [{}])[0].get("delta") or {}
                    th = ch.get("reasoning") or ch.get("reasoning_content")
                    if th:
                        yield {"think": th}
                    if ch.get("content"):
                        n += 1
                        yield {"t": ch["content"]}
    except httpx.HTTPError as e:
        yield {"fail": 0, "text": f"Couldn't reach {p['name']} ({type(e).__name__}). Check the internet."}
        return
    sec = time.time() - t0
    yield {"done": True, "tps": round(n / sec, 1) if sec > 0 else None, "tokens": n}


# ------------------------------------------------------------------ safe fetching (no home-network addresses)
def public_url(url: str) -> bool:
    try:
        u = urlparse(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            return False
        for info in socket.getaddrinfo(u.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except Exception:
        return False


def _compact(data, limit=5000) -> str:
    if isinstance(data, (dict, list)):
        s = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    else:
        s = str(data)
    return s[:limit] + ("…" if len(s) > limit else "")


# ------------------------------------------------------------------ connectors (v1.8: only Cyclone)
CONNECTORS: dict = {}
SPECIAL = {
    "cyclone": {"id": "cyclone", "name": "Cyclone", "cat": "Your apps",
                "desc": "Fan speeds and temperatures from Cyclone on this PC (type @cyclone)"},
}


def catalog() -> list[dict]:
    return list(SPECIAL.values())


MENTION = re.compile(r"^\s*@([a-z0-9]+)\b[\s:,-]*(.*)$", re.I | re.S)


def parse_mention(text: str) -> tuple[str, str] | None:
    m = MENTION.match(text or "")
    if m and m.group(1).lower() in SPECIAL:
        return m.group(1).lower(), m.group(2).strip()
    return None


# ------------------------------------------------------------------ Cyclone (fan app on the same PC)
def cyclone_token() -> str:
    import os
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    for p in (Path(base) / "Cyclone" / "token.txt", Path.home() / ".cyclone" / "token.txt"):
        try:
            return p.read_text().strip()
        except Exception:
            continue
    return ""


async def cyclone_state() -> dict:
    tok = cyclone_token()
    async with httpx.AsyncClient(timeout=4) as cl:
        try:
            ping = (await cl.get("http://127.0.0.1:47821/api/ping")).json()
        except Exception:
            raise RuntimeError("Cyclone isn't running on this PC. Open Cyclone, then try again.")
        if not tok:
            raise RuntimeError("Cyclone is running, but its key wasn't found. Restart Cyclone once.")
        r = await cl.get("http://127.0.0.1:47821/api/state", headers={"X-Cyclone-Token": tok})
        if r.status_code != 200:
            raise RuntimeError("Cyclone didn't let Nyvorra in. Restart Cyclone once.")
        d = r.json()
    fans = [{"name": f.get("name"), "rpm": f.get("rpm"), "percent": f.get("percent") or f.get("duty"),
             "mode": f.get("mode")} for f in d.get("fans") or []]
    return {"cyclone_version": ping.get("version"), "metrics": d.get("metrics"), "fans": fans,
            "profile": (d.get("settings") or {}).get("profile")}


# ------------------------------------------------------------------ web window (Admin): pages loaded by this PC
STRIP = re.compile(r"<(script|noscript|iframe|object|embed|frame|frameset)\b.*?</\1\s*>|<(script|iframe|object|embed|meta[^>]+http-equiv)[^>]*/?>",
                   re.I | re.S)
ON_ATTR = re.compile(r"\s(on[a-z]+)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)


def rewrite_page(html: str, base: str, viewer: str) -> str:
    html = STRIP.sub("", html)
    html = ON_ATTR.sub("", html)
    html = re.sub(r"javascript:", "#", html, flags=re.I)

    def link(m):
        attr, q, url = m.group(1), m.group(2), m.group(3)
        absu = urljoin(base, url.strip())
        if attr.lower() == "href" and not absu.lower().endswith((".css", ".ico", ".png", ".jpg", ".svg", ".woff", ".woff2")):
            return f'{attr}={q}{viewer}{quote(absu, safe="")}{q} target="_self"'
        return f"{attr}={q}{absu}{q}"
    html = re.sub(r"\b(href|src|action)=([\"'])(.*?)\2", link, html, flags=re.I | re.S)
    html = re.sub(r"\bsrcset=([\"']).*?\1", "", html, flags=re.I | re.S)
    head = f'<meta name="referrer" content="no-referrer"><style>body{{max-width:100%;overflow-x:hidden}}</style>'
    return re.sub(r"<head[^>]*>", lambda m: m.group(0) + head, html, count=1, flags=re.I) if "<head" in html.lower() else head + html


# ------------------------------------------------------------------ Studio: multi-file projects the AI edits
STUDIO_KINDS = {
    "webgame": ("Web game", {"index.html": """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>My game</title><link rel="stylesheet" href="style.css"></head>
<body><canvas id="game"></canvas><script src="game.js"></script></body></html>
""", "style.css": "html,body{margin:0;height:100%;background:#0b0d12;overflow:hidden}\ncanvas{display:block;width:100vw;height:100vh}\n",
        "game.js": """const c = document.getElementById('game'), g = c.getContext('2d');
function fit(){ c.width = innerWidth * devicePixelRatio; c.height = innerHeight * devicePixelRatio; }
addEventListener('resize', fit); fit();
let t0 = performance.now();
function loop(t){ const dt = Math.min(0.05, (t - t0) / 1000); t0 = t;
  g.fillStyle = '#0b0d12'; g.fillRect(0, 0, c.width, c.height);
  g.fillStyle = '#8b7bff'; g.font = `${40 * devicePixelRatio}px system-ui`; g.textAlign = 'center';
  g.fillText('Ask the AI to build your game', c.width / 2, c.height / 2);
  requestAnimationFrame(loop); }
requestAnimationFrame(loop);
"""}),
    "website": ("Website", {"index.html": """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>My site</title><link rel="stylesheet" href="style.css"></head>
<body><main><h1>My site</h1><p>Ask the AI to build this page.</p></main><script src="app.js"></script></body></html>
""", "style.css": "body{font:16px/1.6 system-ui,sans-serif;margin:0;background:#f6f6f3;color:#1c1c22}\nmain{max-width:760px;margin:40px auto;padding:0 18px}\n",
        "app.js": "// Your JavaScript goes here\n"}),
    "python": ("Python app", {"main.py": "def main():\n    print(\"Hello from Nyvorra Studio\")\n\n\nif __name__ == \"__main__\":\n    main()\n"}),
}

STUDIO_SYSTEM = """You are the coding AI inside Nyvorra Studio, a small code editor with live preview.
The user's project files are below. Change the project to do what the user asks.
RULES:
- First write 1-3 short lines: what you'll change (a mini plan).
- Then send EVERY file you create or change, each one COMPLETE, in exactly this format:
=== FILE: path/name.ext ===
(the whole file)
=== END ===
- Never send part of a file, "...", or "rest unchanged". Files you don't send stay as they are.
- To delete a file, send: === DELETE: path/name.ext ===
- Web projects: index.html is the start page; keep CSS in .css files and JS in .js files linked from index.html.
  No outside libraries, fonts or images unless the user asks: draw with canvas/CSS. Games need keyboard AND touch
  controls, requestAnimationFrame with delta time, a start screen, score and restart.
- Write clean, working code. Before you answer, check it in your head: every variable defined, every element id
  matches, no syntax errors, events wired up.
- End with one short line on how to try it."""

FILE_RE = re.compile(r"^=== FILE: *(.+?) *===\s*\n(.*?)\n=== END ===", re.S | re.M)
DEL_RE = re.compile(r"^=== DELETE: *(.+?) *===", re.M)
SAFE_PATH = re.compile(r"^[A-Za-z0-9_\-][A-Za-z0-9_\-./]{0,120}$")


def parse_files(text: str) -> tuple[dict, list]:
    files, dels = {}, []
    for m in FILE_RE.finditer(text or ""):
        path = m.group(1).strip().lstrip("/")
        body = m.group(2)
        body = re.sub(r"^```[a-zA-Z0-9]*\n", "", body)
        body = re.sub(r"\n```\s*$", "", body)
        if SAFE_PATH.match(path) and ".." not in path:
            files[path] = body + ("\n" if not body.endswith("\n") else "")
    for m in DEL_RE.finditer(text or ""):
        path = m.group(1).strip().lstrip("/")
        if SAFE_PATH.match(path) and ".." not in path:
            dels.append(path)
    return files, dels
