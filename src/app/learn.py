"""
Sprout: the Nyvorra model that learns (Alpha and up).

Honest version of "learns": Sprout does not change the AI's weights (that needs a big graphics card and hours).
It gets better by REMEMBERING, on this computer only:

  - facts and likes you tell it ("remember that I play on a laptop", "call me Nico")
  - how you want answers ("shorter", "no emoji", "explain it like I'm 12")
  - corrections: when you press thumbs-down and say what it should have said
  - answers you pressed thumbs-up on (kept as examples of what you like)
  - things it noticed by itself in a chat (can be turned off; every one can be seen and deleted)

Before each answer Sprout finds the few lessons that match your message and hands them to the AI.
Nothing here is ever uploaded. Everything lives in app/data/learn.json and can be exported or cleared.
"""
from __future__ import annotations

import json
import math
import re
import secrets
import threading
import time
from pathlib import Path

KINDS = {
    "fact": "About you",            # things about the person or their world
    "pref": "How you like answers",  # style and format wishes
    "fix": "Corrections",           # "when asked X, the right answer is Y"
    "good": "Answers you liked",    # a question and an answer they approved
}
MAX_ITEMS = 300
MAX_TEXT = 300
MAX_ANSWER = 700

STOP = set("""a about above after again all also am an and any are as at be because been before being below between both but
by can could did do does doing down during each few for from further had has have having he her here hers him his how i if
in into is it its itself just me more most my myself no nor not now of off on once only or other our ours out over own same
she should so some such than that the their theirs them then there these they this those through to too under until up us
very was we were what when where which while who whom why will with would you your yours yourself please thanks thank hey
hello hi ok okay yeah yes""".split())

# Never keep these, even if the person (or the AI) asks: they are secrets, not preferences.
_SECRET = [
    re.compile(r"\b(password|passcode|passphrase|pin(?: code)?|cvv|cvc|security code|otp|2fa code)\b\s*(is|are|:|=)", re.I),
    re.compile(r"\b(api[ _-]?key|secret|token|private key|seed phrase|recovery phrase)\b\s*(is|are|:|=)", re.I),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"\bNYV-[A-Z2-7\-]{20,}"),
    re.compile(r"\b(?:\d[ -]?){13,19}\b"),                 # card-like numbers
    re.compile(r"\b\d{3}[- ]?\d{2}[- ]?\d{4}\b"),           # social-insurance style numbers
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}"),
]


def looks_secret(text: str) -> bool:
    t = text or ""
    return any(p.search(t) for p in _SECRET)


def toks(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z0-9']+", (text or "").lower()):
        w = w.strip("'")
        if len(w) >= 3 and w not in STOP:
            out.add(w[:-1] if w.endswith("s") and len(w) > 4 else w)
    return out


def similar(a: str, b: str) -> float:
    x, y = toks(a), toks(b)
    if not x or not y:
        return 0.0
    return len(x & y) / len(x | y)


class Memory:
    """The lessons file. Small, so every call just reads and writes it under one lock."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.RLock()

    # ---- storage
    def load(self) -> dict:
        with self.lock:
            try:
                d = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                d = {}
            d.setdefault("on", True)
            d.setdefault("auto", True)
            d.setdefault("items", [])
            return d

    def save(self, d: dict) -> None:
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)

    # ---- changing it
    def add(self, kind: str, text: str, src: str = "you", q: str = "", a: str = "") -> dict | None:
        """Adds one lesson. Returns it, or None if it was refused (empty, a secret, or not a known kind)."""
        kind = kind if kind in KINDS else "fact"
        text = " ".join(str(text or "").split())[:MAX_TEXT]
        q = " ".join(str(q or "").split())[:MAX_TEXT]
        a = str(a or "").strip()[:MAX_ANSWER]
        if kind == "good":
            text = text or q
        if len(text) < 3 or looks_secret(text + " " + q + " " + a):
            return None
        with self.lock:
            d = self.load()
            now = time.time()
            for it in d["items"]:
                if it["kind"] == kind and similar(it["text"], text) >= 0.72:
                    it["count"] = it.get("count", 1) + 1          # seen again: it matters more
                    it["last"] = now
                    if len(text) >= len(it["text"]):
                        it["text"] = text
                    if a:
                        it["a"], it["q"] = a, q
                    self.save(d)
                    return it
            it = {"id": secrets.token_hex(4), "kind": kind, "text": text, "src": src, "count": 1,
                  "created": now, "last": now}
            if q:
                it["q"] = q
            if a:
                it["a"] = a
            d["items"].append(it)
            if len(d["items"]) > MAX_ITEMS:                       # drop the least used, oldest first
                d["items"].sort(key=lambda x: (x.get("count", 1), x.get("last", 0)))
                d["items"] = d["items"][len(d["items"]) - MAX_ITEMS:]
            self.save(d)
            return it

    def tag(self, lid: str, xid: str) -> None:
        """Marks which chat answer a lesson was noticed in, so the page shows it under the right message."""
        with self.lock:
            d = self.load()
            for it in d["items"]:
                if it["id"] == lid:
                    it["xid"] = xid
                    self.save(d)
                    return

    def delete(self, lid: str) -> bool:
        with self.lock:
            d = self.load()
            n = len(d["items"])
            d["items"] = [x for x in d["items"] if x["id"] != lid]
            self.save(d)
            return len(d["items"]) < n

    def edit(self, lid: str, text: str) -> bool:
        text = " ".join(str(text or "").split())[:MAX_TEXT]
        if len(text) < 3 or looks_secret(text):
            return False
        with self.lock:
            d = self.load()
            for it in d["items"]:
                if it["id"] == lid:
                    it["text"] = text
                    self.save(d)
                    return True
        return False

    def set_flag(self, key: str, val: bool) -> None:
        with self.lock:
            d = self.load()
            d[key] = bool(val)
            self.save(d)

    def clear(self) -> int:
        with self.lock:
            d = self.load()
            n = len(d["items"])
            d["items"] = []
            self.save(d)
            return n

    def forget_like(self, text: str) -> int:
        """"forget that I like pizza": removes the lessons that match best."""
        with self.lock:
            d = self.load()
            keep, gone = [], 0
            for it in d["items"]:
                if similar(it["text"], text) >= 0.5 or (toks(text) and toks(text) <= toks(it["text"])):
                    gone += 1
                else:
                    keep.append(it)
            d["items"] = keep
            self.save(d)
            return gone

    # ---- using it
    def relevant(self, query: str, k: int = 6) -> list[dict]:
        d = self.load()
        items = d["items"]
        if not d["on"] or not items:
            return []
        qt = toks(query)
        df: dict[str, int] = {}
        for it in items:
            for w in toks(it["text"] + " " + it.get("q", "")):
                df[w] = df.get(w, 0) + 1
        n = len(items)
        now = time.time()
        scored = []
        for it in items:
            iw = toks(it["text"] + " " + it.get("q", ""))
            overlap = sum(math.log(1 + n / df[w]) for w in (qt & iw))
            if it["kind"] == "pref":
                overlap += 1.2                                    # style wishes always matter a little
            if overlap <= 0:
                continue
            fresh = 1.0 / (1.0 + (now - it.get("last", now)) / (86400 * 45))
            scored.append((overlap * (1 + 0.15 * min(it.get("count", 1), 5)) * (0.7 + 0.3 * fresh), it))
        scored.sort(key=lambda x: -x[0])
        return [it for _s, it in scored[:k]]

    def block(self, query: str) -> tuple[str, list[str]]:
        """The text added to the AI's instructions for this message, and the ids of the lessons used."""
        used = self.relevant(query, 7)
        if not used:
            return "", []
        facts = [x for x in used if x["kind"] in ("fact", "pref")]
        fixes = [x for x in used if x["kind"] == "fix"]
        goods = [x for x in used if x["kind"] == "good"][:2]
        out = ["WHAT YOU HAVE LEARNED ABOUT THIS PERSON (from earlier chats on their own computer). Use it when it helps. "
               "Don't recite this list and don't say you were given it unless they ask what you've learned."]
        for x in facts:
            out.append(f"- {x['text']}")
        for x in fixes:
            out.append(f"- Correction: {x['text']}")
        for x in goods:
            out.append(f"- They liked an answer like this. Question: {x.get('q') or x['text']}\n  Answer: {(x.get('a') or '')[:420]}")
        return "\n".join(out), [x["id"] for x in used]

    def touch(self, ids: list[str]) -> None:
        if not ids:
            return
        with self.lock:
            d = self.load()
            now = time.time()
            for it in d["items"]:
                if it["id"] in ids:
                    it["used"] = it.get("used", 0) + 1
                    it["last_used"] = now
            self.save(d)

    def view(self) -> dict:
        d = self.load()
        items = sorted(d["items"], key=lambda x: -x.get("created", 0))
        by = {k: 0 for k in KINDS}
        for it in items:
            by[it["kind"]] = by.get(it["kind"], 0) + 1
        return {"on": d["on"], "auto": d["auto"], "items": items, "kinds": KINDS, "counts": by, "total": len(items),
                "max": MAX_ITEMS}


# ---------------------------------------------------------------------------------------------- what to notice

REMEMBER_RE = re.compile(r"^\s*(?:hey\s+|ok\s+|okay\s+)?(?:sprout[,:]?\s+)?(?:please\s+)?(?:remember|note|learn|keep in mind|"
                         r"don'?t forget)\s+(?:that\s+|this[:,]?\s+)?(.{3,300})$", re.I | re.S)
FORGET_RE = re.compile(r"^\s*(?:sprout[,:]?\s+)?(?:please\s+)?(?:forget|stop remembering|delete)\s+(?:that\s+|about\s+)?(.{3,200})$",
                       re.I | re.S)


def parse_remember(msg: str) -> str | None:
    m = REMEMBER_RE.match(msg or "")
    return " ".join(m.group(1).split()) if m else None


def parse_forget(msg: str) -> str | None:
    m = FORGET_RE.match(msg or "")
    return " ".join(m.group(1).split()) if m else None


def kind_of(text: str) -> str:
    """A style wish or a fact? 'always answer short' is a wish; 'I have a dog' is a fact."""
    t = (text or "").lower()
    if re.search(r"\b(always|never|answer|reply|respond|explain|use|keep it|shorter|longer|simple|detail|format|tone|"
                 r"emoji|bullet|steps?|call me|address me|speak|write)\b", t) and not re.match(r"^(i am|i'm|i have|my)\b", t):
        return "pref"
    return "fact"


_CUES = re.compile(r"\b(i|i'm|im|i've|ive|my|mine|me|we|our|prefer|always|never|don'?t|stop|instead|actually|wrong|"
                   r"not what|no,|call me|i like|i love|i hate|i want|i need|i use|i play|i make)\b", re.I)


def worth_noticing(question: str) -> bool:
    """A cheap check before using the AI to look for lessons: only messages that talk about the person or
    correct the AI are worth the extra work."""
    q = (question or "").strip()
    return 12 <= len(q) <= 1200 and bool(_CUES.search(q))


EXTRACT_PROMPT = """You help an assistant remember useful things about the person it talks to.
Read the person's message (and the assistant's reply). Write down at most 2 short, lasting lessons.
Only write something if the PERSON said it about themselves, or told the assistant how they want answers.
Good lessons: "Likes short answers", "Plays Roblox on a laptop", "Wants code with comments", "Is called Nico".
Never write: passwords, keys, card or ID numbers, health or money details, anything about other people,
anything that is only about this one question, or guesses about the person.
Answer ONLY with JSON like {"lessons":[{"kind":"fact","text":"..."},{"kind":"pref","text":"..."}]}.
kind is "fact" (about them) or "pref" (how they want answers). If there is nothing worth keeping: {"lessons":[]}."""

EXTRACT_SCHEMA = {"type": "object", "properties": {"lessons": {"type": "array", "items": {
    "type": "object", "properties": {"kind": {"type": "string", "enum": ["fact", "pref"]}, "text": {"type": "string"}},
    "required": ["kind", "text"]}}}, "required": ["lessons"]}


def parse_extract(text: str) -> list[tuple[str, str]]:
    """The lessons from the AI's reply. Tolerant: JSON first, then plain "- fact: ..." lines."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    out: list[tuple[str, str]] = []
    try:
        m = re.search(r"\{.*\}", text, re.S)
        d = json.loads(m.group(0)) if m else {}
        for x in (d.get("lessons") or [])[:2]:
            t = " ".join(str((x or {}).get("text", "")).split())
            k = (x or {}).get("kind")
            if t:
                out.append((k if k in ("fact", "pref") else kind_of(t), t))
    except Exception:
        for line in text.splitlines()[:4]:
            line = re.sub(r"^[\s\-*\d.)]+", "", line).strip()
            if 6 <= len(line) <= 200 and not line.startswith(("{", "[")):
                out.append((kind_of(line), line))
    return out[:2]


def export_text(mem: Memory) -> str:
    v = mem.view()
    lines = ["What Sprout has learned (Nyvorra)", ""]
    for kind, name in KINDS.items():
        rows = [x for x in v["items"] if x["kind"] == kind]
        if not rows:
            continue
        lines.append(name.upper())
        for x in rows:
            lines.append(f"- {x['text']}" + (f"  [{x['a'][:160]}]" if x.get("a") else ""))
        lines.append("")
    return "\n".join(lines)
