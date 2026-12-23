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
    (r"^lfm|^liquid", "Liquid AI"), (r"^mimo|^xiaomi", "Xiaomi"), (r"^smollm|^huggingface", "Hugging Face"), (r"^falcon", "TII"),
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
    "gemini": {"name": "Google AI Studio (Gemini)", "base": "https://generativelanguage.googleapis.com/v1beta/openai",
               "key_url": "https://aistudio.google.com/apikey", "blurb": "Google's Gemini models. Free key with daily limits. Very good at code.",
               "day_limit": 250},
    "groq": {"name": "Groq", "base": "https://api.groq.com/openai/v1", "key_url": "https://console.groq.com/keys",
             "blurb": "Very fast. Free key with daily limits (gpt-oss, Qwen, Kimi, Llama and more).", "day_limit": 1000},
    "openrouter": {"name": "OpenRouter", "base": "https://openrouter.ai/api/v1", "key_url": "https://openrouter.ai/keys",
                   "blurb": "Many companies through one key. Only the free models (:free) are listed. About 50 free requests a day.",
                   "free_only": True, "day_limit": 50},
    "zai": {"name": "Z.ai (GLM)", "base": "https://api.z.ai/api/paas/v4", "key_url": "https://z.ai/manage-apikey/apikey-list",
            "blurb": "GLM models. The Flash models are free.", "only": r"flash", "day_limit": 0},
    "nvidia": {"name": "NVIDIA", "base": "https://integrate.api.nvidia.com/v1", "key_url": "https://build.nvidia.com/",
               "blurb": "NVIDIA's catalog of open models. Free for trying things out.", "day_limit": 0},
    "cerebras": {"name": "Cerebras", "base": "https://api.cerebras.ai/v1", "key_url": "https://cloud.cerebras.ai/",
                 "blurb": "Extremely fast. A free trial with a daily token limit.", "day_limit": 0},
}

# Which free models are best at making games and code, best first. Matched against the names each service lists,
# so new versions are picked up by themselves.
GAME_RANK = [r"gemini-4-hydrogen|hydrogen", r"gemini-3\.8-flash", r"gemini-3\.5-flash", r"nemotron-3-ultra", r"kimi-k3",
             r"qwen3\.8-27b|qwen3\.8", r"glm-5\.3-flash", r"kimi-k2", r"qwen3-coder|qwen-3-coder", r"glm-4\.7-flash",
             r"gpt-oss-120b", r"deepseek-v4|deepseek-r1", r"muse-ember", r"flint", r"qwen3\.6|qwen3-32b", r"gemma-4-31b",
             r"llama-3\.3-70b", r"gemini-3\.\d-flash-lite|gemini-.*flash"]


def game_score(model_id: str) -> int:
    m = (model_id or "").lower()
    for i, pat in enumerate(GAME_RANK):
        if re.search(pat, m):
            return len(GAME_RANK) - i
    return 0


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
        if p.get("only") and not re.search(p["only"], mid, re.I):
            continue
        if re.search(r"embed|whisper|tts|guard|moderation|image|audio|rerank|transcribe|vision-preview", mid, re.I):
            continue
        ids.append(mid.removeprefix("models/"))
    return sorted(set(ids))[:200]


PAID_WORDS = re.compile(r"payment|billing|credit|paid|upgrade|insufficient|pricing|subscribe|subscription|no longer free|"
                        r"not available on the free|free tier.*(ended|removed)|deprecated|decommission|not found|does not exist|"
                        r"no endpoints found", re.I)


def not_free(status: int, text: str) -> bool:
    """True when a service says a model costs money now, or was taken away."""
    if status == 402:
        return True
    if status in (400, 403, 404, 410) and PAID_WORDS.search(text or ""):
        return True
    return False


def mark_unfree(store, model: str) -> None:
    import time as _t
    un = dict(store.get("unfree") or {})
    un[model] = _t.time()
    store.set("unfree", un)


RETIRED = {"github": "GitHub Models", "mistral": "Mistral AI", "hf": "Hugging Face"}   # free plans ended in 2026


def note_usage(store, prov: str, headers, status: int) -> None:
    """Remembers today's use and the limits the service reports, for the limit bar."""
    import datetime as _dt
    today = _dt.date.today().isoformat()
    u = dict((store.get("usage") or {}).get(prov) or {})
    if u.get("day") != today:
        u = {"day": today, "used": 0}
    u["used"] = u.get("used", 0) + 1
    h = {k.lower(): v for k, v in headers.items()}
    for src, dst in (("x-ratelimit-limit-requests", "limit"), ("x-ratelimit-remaining-requests", "left"),
                     ("x-ratelimit-limit", "limit"), ("x-ratelimit-remaining", "left"),
                     ("x-ratelimit-limit-requests-day", "limit"), ("x-ratelimit-remaining-requests-day", "left"),
                     ("x-ratelimit-limit-tokens", "tok_limit"), ("x-ratelimit-remaining-tokens", "tok_left"),
                     ("x-ratelimit-reset-requests", "reset"), ("x-ratelimit-reset", "reset")):
        if src in h:
            try:
                u[dst] = float(h[src]) if dst != "reset" else h[src]
            except ValueError:
                u[dst] = h[src]
    if status == 429:
        u["left"] = 0
        u["hit"] = True
    usage = dict(store.get("usage") or {})
    usage[prov] = u
    store.set("usage", usage)


def usage_view(store) -> dict:
    """{provider: {used, limit, left, pct}} for today."""
    import datetime as _dt
    today = _dt.date.today().isoformat()
    out = {}
    for prov, p in PROVIDERS.items():
        u = (store.get("usage") or {}).get(prov) or {}
        if u.get("day") != today:
            u = {"used": 0}
        limit = u.get("limit") or p.get("day_limit") or 0
        left = u.get("left") if u.get("left") is not None else (max(0, limit - u.get("used", 0)) if limit else None)
        pct = (1 - (left / limit)) * 100 if limit and left is not None else None
        out[prov] = {"used": u.get("used", 0), "limit": limit, "left": left, "pct": round(pct, 1) if pct is not None else None,
                     "hit": bool(u.get("hit")), "reset": u.get("reset")}
    return out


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
                note_usage(store, prov, r.headers, r.status_code)
                if r.status_code != 200:
                    txt = (await r.aread()).decode("utf-8", "replace")[:400]
                    if not_free(r.status_code, txt):
                        mark_unfree(store, model)
                        yield {"fail": 402, "text": "This model isn't free any more, so Nyvorra now shows it as In development. "
                                                   "Pick another model (Best free for games picks one by itself)."}
                        return
                    msg = {401: "The key was refused.", 403: "The key isn't allowed to use this model.",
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
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<title>My game</title><link rel="stylesheet" href="style.css"></head>
<body><canvas id="game"></canvas><script src="engine.js"></script><script src="game.js"></script></body></html>
""", "style.css": "html,body{margin:0;height:100%;background:#0b0d12;overflow:hidden;touch-action:none;user-select:none}\ncanvas{display:block;width:100vw;height:100vh}\n",
        "engine.js": """// Small game engine: screen, input (keys, mouse, touch), sound, particles, helpers.
const E = (() => {
  const c = document.getElementById('game'), g = c.getContext('2d');
  const W = 960, H = 540;                                   // game units; the screen scales to fit
  let scale = 1, ox = 0, oy = 0;
  function fit(){ const d = devicePixelRatio || 1; c.width = innerWidth * d; c.height = innerHeight * d;
    scale = Math.min(c.width / W, c.height / H); ox = (c.width - W * scale) / 2; oy = (c.height - H * scale) / 2; }
  addEventListener('resize', fit); fit();
  const keys = {}, pressed = {};
  addEventListener('keydown', e => { if (!keys[e.code]) pressed[e.code] = true; keys[e.code] = true; if (['Space','ArrowUp','ArrowDown'].includes(e.code)) e.preventDefault(); });
  addEventListener('keyup', e => { keys[e.code] = false; });
  const pointer = { x: W / 2, y: H / 2, down: false, tapped: false };
  function toGame(ev){ const r = c.getBoundingClientRect(), d = c.width / r.width; pointer.x = ((ev.clientX - r.left) * d - ox) / scale; pointer.y = ((ev.clientY - r.top) * d - oy) / scale; }
  c.addEventListener('pointerdown', e => { toGame(e); pointer.down = true; pointer.tapped = true; });
  addEventListener('pointermove', toGame); addEventListener('pointerup', () => { pointer.down = false; });
  let ac = null;
  function beep(freq = 440, time = 0.1, type = 'square', vol = 0.05){
    try{ ac = ac || new AudioContext(); const o = ac.createOscillator(), v = ac.createGain(); o.type = type; o.frequency.value = freq;
      v.gain.setValueAtTime(vol, ac.currentTime); v.gain.exponentialRampToValueAtTime(0.0001, ac.currentTime + time);
      o.connect(v).connect(ac.destination); o.start(); o.stop(ac.currentTime + time); }catch(e){}
  }
  const parts = [];
  function burst(x, y, color = '#fff', n = 14, speed = 220){
    for (let i = 0; i < n; i++){ const a = Math.random() * Math.PI * 2, s = speed * (0.3 + Math.random());
      parts.push({ x, y, vx: Math.cos(a) * s, vy: Math.sin(a) * s, life: 0.5 + Math.random() * 0.4, color }); }
  }
  function updateParts(dt){ for (let i = parts.length - 1; i >= 0; i--){ const p = parts[i]; p.x += p.vx * dt; p.y += p.vy * dt; p.vx *= 0.96; p.vy *= 0.96; p.life -= dt; if (p.life <= 0) parts.splice(i, 1); } }
  function drawParts(){ for (const p of parts){ g.globalAlpha = Math.max(0, Math.min(1, p.life * 2)); g.fillStyle = p.color; g.fillRect(p.x - 2, p.y - 2, 4, 4); } g.globalAlpha = 1; }
  const hit = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
  const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  const rand = (a, b) => a + Math.random() * (b - a);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const save = (k, v) => { try{ localStorage.setItem(k, JSON.stringify(v)); }catch(e){} };
  const load = (k, d) => { try{ const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); }catch(e){ return d; } };
  function text(t, x, y, size = 24, color = '#fff', align = 'center'){ g.fillStyle = color; g.font = `bold ${size}px system-ui, sans-serif`; g.textAlign = align; g.textBaseline = 'middle'; g.fillText(t, x, y); }
  function run(update, draw){
    let last = performance.now();
    function frame(now){ const dt = Math.min(0.05, (now - last) / 1000); last = now;
      update(dt); updateParts(dt);
      g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = '#000'; g.fillRect(0, 0, c.width, c.height);
      g.setTransform(scale, 0, 0, scale, ox, oy); g.save(); g.beginPath(); g.rect(0, 0, W, H); g.clip();
      draw(g); drawParts(); g.restore();
      for (const k in pressed) delete pressed[k]; pointer.tapped = false;
      requestAnimationFrame(frame); }
    requestAnimationFrame(frame);
  }
  return { c, g, W, H, keys, pressed, pointer, beep, burst, hit, dist, rand, clamp, save, load, text, run };
})();
""", "game.js": """// The game. E (engine.js) gives: E.W, E.H, E.keys, E.pressed, E.pointer, E.beep(), E.burst(), E.hit(), E.text(), E.run().
const S = { state: 'title', t: 0, score: 0, best: E.load('best', 0) };
function update(dt){
  S.t += dt;
  if (S.state === 'title' && (E.pressed.Space || E.pressed.Enter || E.pointer.tapped)){ S.state = 'play'; E.beep(660, 0.12); }
}
function draw(g){
  g.fillStyle = '#0b0d12'; g.fillRect(0, 0, E.W, E.H);
  if (S.state === 'title'){ E.text('My game', E.W / 2, E.H / 2 - 30, 56, '#8b7bff'); E.text('Ask the AI in Studio to build your game', E.W / 2, E.H / 2 + 30, 22, '#ccc'); }
  else E.text('Playing', E.W / 2, E.H / 2, 40);
}
E.run(update, draw);
"""}),
    "game3d": ("3D web game", {"index.html": """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>My 3D game</title><link rel="stylesheet" href="style.css"></head>
<body><div id="hud">Ask the AI in Studio to build your 3D game</div><script type="module" src="game.js"></script></body></html>
""", "style.css": "html,body{margin:0;height:100%;overflow:hidden;background:#000}\n#hud{position:fixed;left:12px;top:10px;color:#fff;font:bold 18px system-ui;text-shadow:0 1px 3px #000}\n",
        "game.js": """import * as THREE from './three.module.min.mjs';   // three.js comes with Nyvorra
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setSize(innerWidth, innerHeight); renderer.setPixelRatio(Math.min(2, devicePixelRatio)); document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color('#0b1020');
const camera = new THREE.PerspectiveCamera(60, innerWidth / innerHeight, 0.1, 500); camera.position.set(0, 3, 6);
scene.add(new THREE.HemisphereLight('#ffffff', '#334', 1.2));
const sun = new THREE.DirectionalLight('#ffffff', 1.5); sun.position.set(4, 8, 3); scene.add(sun);
const cube = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ color: '#8b7bff' })); scene.add(cube);
const ground = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), new THREE.MeshStandardMaterial({ color: '#1e293b' }));
ground.rotation.x = -Math.PI / 2; ground.position.y = -0.5; scene.add(ground);
camera.lookAt(cube.position);
addEventListener('resize', () => { camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight); });
const clock = new THREE.Clock();
renderer.setAnimationLoop(() => { const dt = clock.getDelta(); cube.rotation.y += dt; renderer.render(scene, camera); });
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
  No outside libraries, fonts or images from the internet: draw with canvas, CSS or SVG. The preview runs in a
  locked frame, so wrap localStorage in try/catch.
- 2D web games: if engine.js is in the project, BUILD ON IT (E.run, E.keys, E.pressed, E.pointer, E.burst, E.beep,
  E.hit, E.text, E.save/E.load) instead of rewriting it. Games need keyboard AND touch, delta time, a title screen,
  score and best score, game over and restart, juicy feedback (particles, screen shake, sounds), and difficulty that
  grows. Split big games into files (player.js, enemies.js, levels.js) loaded in order before game.js.
- 3D web games: use `import * as THREE from './three.module.min.mjs'` (three.js r170 is built in, don't send it).
- If the user reports errors from the preview, fix exactly those first.
- Write clean, working code. Before you answer, check it in your head: every variable defined, every element id
  matches, no syntax errors, events wired up.
- End with one short line on how to try it."""

FILE_RE = re.compile(r"^=== FILE: *(.+?) *===\s*\n(.*?)\n=== END ===", re.S | re.M)
DEL_RE = re.compile(r"^=== DELETE: *(.+?) *===", re.M)
SAFE_PATH = re.compile(r"^[A-Za-z0-9_\-][A-Za-z0-9_\-./]{0,120}$")


FENCE = re.compile(r"(?:^|\n)(?:[#*`> ]*(?:file(?:name)?\s*[:=]\s*)?`?([\w./-]+\.(?:html|css|js|mjs|json|py|txt|md|svg))`?\**:?\s*\n)?"
                   r"```([a-zA-Z0-9]*)[^\n]*\n(.*?)\n```", re.S | re.I)
LANG_FILE = {"html": "index.html", "htm": "index.html", "css": "style.css", "js": "game.js", "javascript": "game.js",
             "py": "main.py", "python": "main.py", "json": "data.json"}


def parse_files_loose(text: str, existing: dict) -> dict:
    """For models that don't follow the === FILE === format: code blocks, named by a heading/label or by their language."""
    out = {}
    js_main = next((f for f in ("game.js", "app.js", "main.js") if f in existing), "game.js")
    for m in FENCE.finditer(text or ""):
        name, lang, body = (m.group(1) or "").strip(), (m.group(2) or "").lower(), m.group(3)
        if not name:
            name = LANG_FILE.get(lang, "")
            if name == "game.js":
                name = js_main
            if not name:
                continue
        name = name.lstrip("./")
        if SAFE_PATH.match(name) and ".." not in name and name not in out:
            out[name] = body + "\n"
    # a single whole HTML page with everything inline replaces index.html
    return out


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


# ------------------------------------------------------------------ Motion: videos made of shapes (Alpha and up)
MOTION_SYSTEM = """You make short animated videos out of SHAPES and TEXT (motion graphics, like an explainer or a
title sequence), not pictures. Reply with ONE JSON object only, no other text. The canvas is 1000 units wide;
its height is given below. Times are in seconds.
{
 "title": "short name",
 "bg": ["#top colour", "#bottom colour"],
 "items": [
  {"type": "circle|rect|triangle|star|ring|heart|polygon|line|text",
   "color": "#hex", "color2": "#hex (optional gradient)", "stroke": "#hex (optional outline)",
   "size": 80, "w": 200, "h": 120, "sides": 6, "radius": 12,
   "text": "for text only", "font": "bold|normal|black", "align": "center|left|right",
   "start": 0, "end": 8,
   "keys": [{"t": 0, "x": 500, "y": 280, "s": 0, "r": 0, "a": 0}, {"t": 0.6, "s": 1, "a": 1}],
   "ease": "out|in|inOut|linear|bounce|elastic|back",
   "spin": 0, "pulse": 0, "float": 0, "glow": 0, "typing": false}
 ],
 "particles": [{"kind": "confetti|stars|snow|bubbles|sparks", "color": "#hex", "count": 60, "start": 2, "end": 6}]
}
- keys: x, y (centre), s (scale), r (degrees), a (opacity 0-1). Leave out what doesn't change; earlier values carry on.
- spin = degrees per second, pulse = 0-0.3 breathing scale, float = up-down bob in units, glow = 0-40.
- text: size is the font size (40-120 for titles). typing: true types the text out.
- Make it look professional: 2-5 scenes one after another (items fade or fly out with end), bold colours that go
  together, things moving with easing, text people can read for at least 1.5 seconds, a nice ending.
- Use 8-40 items. Fill the whole length."""

MOTION_TYPES = {"circle", "rect", "triangle", "star", "ring", "heart", "polygon", "line", "text"}
MOTION_EASES = {"out", "in", "inOut", "linear", "bounce", "elastic", "back"}
HEX = re.compile(r"^#[0-9a-fA-F]{3,8}$")


def _num(v, lo, hi, d):
    try:
        v = float(v)
        if v != v:
            return d
        return max(lo, min(hi, v))
    except Exception:
        return d


def _col(v, d):
    return v if isinstance(v, str) and HEX.match(v.strip()) else d


def motion_clean(spec: dict, seconds: float, height: float, title: str = "") -> dict:
    """Keeps only what the player understands, inside safe limits."""
    out = {"title": str(spec.get("title") or title or "Motion")[:80], "duration": seconds, "height": height}
    bg = spec.get("bg")
    if isinstance(bg, str):
        bg = [bg, bg]
    bg = bg if isinstance(bg, list) else []
    out["bg"] = [_col(bg[0] if bg else None, "#0b1020"), _col(bg[1] if len(bg) > 1 else None, "#1a1040")]
    items = []
    for it in (spec.get("items") or [])[:80]:
        if not isinstance(it, dict) or it.get("type") not in MOTION_TYPES:
            continue
        c = {"type": it["type"], "color": _col(it.get("color"), "#8b7bff")}
        for k in ("color2", "stroke"):
            if _col(it.get(k), None):
                c[k] = it[k]
        c["size"] = _num(it.get("size"), 2, 1200, 80)
        c["w"] = _num(it.get("w"), 1, 2000, c["size"] * 2)
        c["h"] = _num(it.get("h"), 1, 2000, c["size"])
        c["sides"] = int(_num(it.get("sides"), 3, 12, 6))
        c["radius"] = _num(it.get("radius"), 0, 400, 0)
        c["start"] = _num(it.get("start"), 0, seconds, 0)
        c["end"] = _num(it.get("end"), c["start"] + 0.1, seconds + 0.01, seconds)
        c["ease"] = it.get("ease") if it.get("ease") in MOTION_EASES else "inOut"
        for k, lo, hi in (("spin", -1440, 1440), ("pulse", 0, 0.5), ("float", 0, 200), ("glow", 0, 60)):
            c[k] = _num(it.get(k), lo, hi, 0)
        if it["type"] == "text":
            c["text"] = str(it.get("text") or "")[:120]
            c["font"] = it.get("font") if it.get("font") in ("bold", "normal", "black") else "bold"
            c["align"] = it.get("align") if it.get("align") in ("center", "left", "right") else "center"
            c["typing"] = bool(it.get("typing"))
            if not c["text"]:
                continue
        keys = []
        for k in (it.get("keys") or [])[:20]:
            if not isinstance(k, dict):
                continue
            kk = {"t": _num(k.get("t"), 0, seconds, 0)}
            for p, lo, hi in (("x", -1000, 2000), ("y", -1000, 3000), ("s", 0, 20), ("r", -7200, 7200), ("a", 0, 1)):
                if k.get(p) is not None:
                    kk[p] = _num(k.get(p), lo, hi, 0)
            keys.append(kk)
        if not keys:
            keys = [{"t": c["start"], "x": 500, "y": height / 2, "s": 1, "r": 0, "a": 1}]
        keys.sort(key=lambda k: k["t"])
        c["keys"] = keys
        items.append(c)
    out["items"] = items
    parts = []
    for p in (spec.get("particles") or [])[:6]:
        if isinstance(p, dict) and p.get("kind") in ("confetti", "stars", "snow", "bubbles", "sparks"):
            parts.append({"kind": p["kind"], "color": _col(p.get("color"), "#ffffff"), "count": int(_num(p.get("count"), 1, 200, 60)),
                          "start": _num(p.get("start"), 0, seconds, 0), "end": _num(p.get("end"), 0, seconds, seconds)})
    out["particles"] = parts
    return out


def motion_fallback(title: str, seconds: float, height: float) -> dict:
    """A simple title animation when the AI's answer couldn't be used."""
    h = height
    words = (title or "Nyvorra").strip()[:60]
    return motion_clean({"title": words, "bg": ["#0b1020", "#2a1060"], "items": [
        {"type": "ring", "color": "#8b7bff", "size": 160, "start": 0, "end": seconds, "spin": 60, "glow": 20,
         "keys": [{"t": 0, "x": 500, "y": h / 2, "s": 0, "a": 0}, {"t": 0.8, "s": 1.6, "a": 0.6}]},
        {"type": "circle", "color": "#38d9c4", "size": 30, "start": 0.4, "end": seconds, "float": 20,
         "keys": [{"t": 0.4, "x": 180, "y": h * 0.3, "s": 0, "a": 0}, {"t": 1.2, "s": 1, "a": 1}]},
        {"type": "star", "color": "#f59e0b", "size": 40, "start": 0.6, "end": seconds, "spin": 90,
         "keys": [{"t": 0.6, "x": 820, "y": h * 0.7, "s": 0, "a": 0}, {"t": 1.4, "s": 1, "a": 1}]},
        {"type": "text", "text": words, "color": "#ffffff", "size": 64, "start": 0.8, "end": seconds, "typing": True, "glow": 12,
         "keys": [{"t": 0.8, "x": 500, "y": h / 2, "a": 1}]}],
        "particles": [{"kind": "sparks", "color": "#c4b5fd", "count": 50, "start": 0, "end": seconds}]}, seconds, h)


ERROR_REPORTER = """<script>(function(){function s(m){try{parent.postMessage({nyvStudio:1,error:String(m).slice(0,400)},'*')}catch(e){}}
addEventListener('error',function(e){if(e.target&&e.target!==window&&(e.target.src||e.target.href)){s('Could not load '+(e.target.src||e.target.href).split('/').pop());return}
s((e.message||'Error')+(e.filename?' ('+e.filename.split('/').pop()+' line '+e.lineno+')':''))},true);
addEventListener('unhandledrejection',function(e){s('Promise error: '+((e.reason&&e.reason.message)||e.reason))});
var ce=console.error;console.error=function(){s([].map.call(arguments,String).join(' '));ce.apply(console,arguments)};
setTimeout(function(){try{parent.postMessage({nyvStudio:1,ok:1},'*')}catch(e){}},2000)})();</script>"""
