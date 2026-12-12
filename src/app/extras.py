"""Nyvorra v1.7 extras (Alpha and Admin): AI presets, sources, connectors (100+ free info connectors, Gmail,
Cyclone), free AI from other companies (API keys), model makers, the AI BIOS and the web window."""
from __future__ import annotations

import datetime as dt
import email
import email.header
import hashlib
import imaplib
import ipaddress
import json
import math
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


def preset_prompt(pid: str) -> str:
    p = PRESETS.get(pid or "none")
    return p[2] if p else ""


def presets_public() -> list[dict]:
    return [{"id": k, "name": v[0], "blurb": v[1]} for k, v in PRESETS.items()]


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


# ------------------------------------------------------------------ 100+ free info connectors
# (id, name, category, what it does, url). {q} = what you type after @id, {qp} = the same for a web path.
C = [
    # Weather & places
    ("weather", "Weather", "Weather & places", "Current weather and 3-day forecast for a place", "special"),
    ("air", "Air quality", "Weather & places", "Air quality and UV for a place", "special"),
    ("sun", "Sunrise & sunset", "Weather & places", "Sunrise, sunset and day length for a place", "special"),
    ("moon", "Moon phase", "Weather & places", "Tonight's moon phase (worked out on your PC)", "special"),
    ("geocode", "Find a place", "Weather & places", "Coordinates and country of a place", "https://geocoding-api.open-meteo.com/v1/search?name={q}&count=5"),
    ("time", "Time zone clock", "Weather & places", "Current time in a time zone, like America/Toronto", "https://timeapi.io/api/time/current/zone?timeZone={q}"),
    ("quakes", "Earthquakes", "Weather & places", "Big earthquakes this week (USGS)", "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/significant_week.geojson"),
    ("country", "Countries", "Weather & places", "Facts about a country", "https://restcountries.com/v3.1/name/{q}"),
    ("holidays", "Holidays", "Weather & places", "Public holidays this year, by country code like CA", "https://date.nager.at/api/v3/PublicHolidays/{year}/{q}"),
    ("zip", "Postal codes (US)", "Weather & places", "Places for a US ZIP code", "https://api.zippopotam.us/us/{q}"),
    ("ukpost", "Postcodes (UK)", "Weather & places", "Details of a UK postcode", "https://api.postcodes.io/postcodes/{q}"),
    ("iplookup", "IP lookup", "Weather & places", "Where an internet address is", "http://ip-api.com/json/{q}"),
    ("universities", "Universities", "Weather & places", "Universities by name", "http://universities.hipolabs.com/search?name={q}"),
    # Knowledge
    ("wiki", "Wikipedia", "Knowledge", "Wikipedia summary of a topic", "https://en.wikipedia.org/api/rest_v1/page/summary/{qp}"),
    ("wikisearch", "Wikipedia search", "Knowledge", "Search Wikipedia", "https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={q}&format=json&srlimit=6"),
    ("wikidata", "Wikidata", "Knowledge", "Find things in Wikidata", "https://www.wikidata.org/w/api.php?action=wbsearchentities&search={q}&language=en&format=json"),
    ("onthisday", "On this day", "Knowledge", "What happened on today's date in history", "https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/events/{mm}/{dd}"),
    ("dictionary", "Dictionary", "Knowledge", "Meaning of an English word", "https://api.dictionaryapi.dev/api/v2/entries/en/{qp}"),
    ("synonyms", "Synonyms", "Knowledge", "Words that mean the same", "https://api.datamuse.com/words?rel_syn={q}&max=20"),
    ("rhymes", "Rhymes", "Knowledge", "Words that rhyme", "https://api.datamuse.com/words?rel_rhy={q}&max=30"),
    ("meanslike", "Means like", "Knowledge", "Words that mean something like a phrase", "https://api.datamuse.com/words?ml={q}&max=20"),
    ("translate", "Translate", "Knowledge", "Translate: text | language code, like hello | fr", "special"),
    ("numbers", "Number facts", "Knowledge", "A fact about a number", "http://numbersapi.com/{qp}"),
    ("datefact", "Date facts", "Knowledge", "A fact about a date like 12/25", "http://numbersapi.com/{qp}/date"),
    ("math", "Calculator", "Knowledge", "Work out a math expression", "https://api.mathjs.org/v4/?expr={q}"),
    ("chemistry", "Chemicals", "Knowledge", "Formula and weight of a chemical (PubChem)", "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{qp}/property/MolecularFormula,MolecularWeight,IUPACName/JSON"),
    ("color", "Colour info", "Knowledge", "Name and values of a hex colour like 1e90ff", "https://www.thecolorapi.com/id?hex={q}"),
    ("palette", "Colour palette", "Knowledge", "A colour scheme from a hex colour", "https://www.thecolorapi.com/scheme?hex={q}&count=5"),
    ("bible", "Bible verse", "Knowledge", "A verse like John 3:16 (public-domain translation)", "https://bible-api.com/{qp}"),
    # Books & study
    ("books", "Open Library", "Books & study", "Find books", "https://openlibrary.org/search.json?q={q}&limit=5"),
    ("googlebooks", "Google Books", "Books & study", "Find books on Google Books", "https://www.googleapis.com/books/v1/volumes?q={q}&maxResults=5"),
    ("gutenberg", "Free classic books", "Books & study", "Free public-domain books (Project Gutenberg)", "https://gutendex.com/books/?search={q}"),
    ("arxiv", "Science papers (arXiv)", "Books & study", "Search science papers", "http://export.arxiv.org/api/query?search_query=all:{q}&max_results=5"),
    ("crossref", "Research papers", "Books & study", "Search published research (Crossref)", "https://api.crossref.org/works?query={q}&rows=5"),
    ("archive", "Internet Archive", "Books & study", "Search the Internet Archive", "https://archive.org/advancedsearch.php?q={q}&fl[]=identifier&fl[]=title&fl[]=year&rows=8&output=json"),
    ("wayback", "Wayback Machine", "Books & study", "Old saved copy of a website", "https://archive.org/wayback/available?url={q}"),
    ("trivia", "Trivia questions", "Books & study", "5 random trivia questions", "https://opentdb.com/api.php?amount=5"),
    # Space
    ("apod", "NASA picture of the day", "Space", "NASA's astronomy picture of the day", "https://api.nasa.gov/planetary/apod?api_key=DEMO_KEY"),
    ("iss", "Where is the ISS", "Space", "The space station's position now", "http://api.open-notify.org/iss-now.json"),
    ("astronauts", "People in space", "Space", "Who is in space right now", "http://api.open-notify.org/astros.json"),
    ("launches", "Rocket launches", "Space", "Upcoming rocket launches", "https://ll.thespacedevs.com/2.2.0/launch/upcoming/?limit=5&mode=list"),
    ("spacex", "SpaceX", "Space", "SpaceX's latest launch", "https://api.spacexdata.com/v5/launches/latest"),
    ("planets", "Planets & moons", "Space", "Facts about a planet or moon", "https://api.le-systeme-solaire.net/rest/bodies?filter[]=englishName,eq,{q}"),
    ("spacenews", "Space news", "Space", "Latest space news", "https://api.spaceflightnewsapi.net/v4/articles/?limit=6&search={q}"),
    # Money & crypto (information only)
    ("currency", "Exchange rates", "Money", "Exchange rates from a currency like CAD", "https://open.er-api.com/v6/latest/{q}"),
    ("frankfurter", "Euro rates", "Money", "Official ECB rates from a currency", "https://api.frankfurter.app/latest?from={q}"),
    ("crypto", "Crypto prices", "Money", "Price of a coin like bitcoin", "https://api.coingecko.com/api/v3/simple/price?ids={q}&vs_currencies=usd,cad&include_24hr_change=true"),
    ("cryptotrend", "Trending coins", "Money", "Coins people are searching for", "https://api.coingecko.com/api/v3/search/trending"),
    ("btcheight", "Bitcoin block height", "Money", "Newest Bitcoin block number", "https://mempool.space/api/blocks/tip/height"),
    ("btcfees", "Bitcoin fees", "Money", "Bitcoin fees right now", "https://mempool.space/api/v1/fees/recommended"),
    ("btchash", "Bitcoin hashrate", "Money", "Bitcoin network hashrate and difficulty", "https://mempool.space/api/v1/mining/hashrate/3d"),
    ("btcdiff", "Bitcoin difficulty", "Money", "Next difficulty change", "https://mempool.space/api/v1/difficulty-adjustment"),
    # Coding & tech
    ("github", "GitHub user", "Coding & tech", "A GitHub profile", "https://api.github.com/users/{qp}"),
    ("ghrepo", "GitHub repo", "Coding & tech", "A repository like owner/name", "https://api.github.com/repos/{q}"),
    ("ghsearch", "GitHub search", "Coding & tech", "Search GitHub repositories", "https://api.github.com/search/repositories?q={q}&per_page=6"),
    ("ghreleases", "GitHub releases", "Coding & tech", "Latest release of owner/name", "https://api.github.com/repos/{q}/releases/latest"),
    ("npm", "npm package", "Coding & tech", "A JavaScript package", "https://registry.npmjs.org/{qp}/latest"),
    ("pypi", "Python package", "Coding & tech", "A Python package on PyPI", "https://pypi.org/pypi/{qp}/json"),
    ("crates", "Rust crate", "Coding & tech", "A Rust package", "https://crates.io/api/v1/crates/{qp}"),
    ("hf", "Hugging Face models", "Coding & tech", "Search AI models on Hugging Face", "https://huggingface.co/api/models?search={q}&limit=8&sort=downloads"),
    ("stackoverflow", "Stack Overflow", "Coding & tech", "Search programming questions", "https://api.stackexchange.com/2.3/search/advanced?order=desc&sort=relevance&q={q}&site=stackoverflow&pagesize=6"),
    ("hn", "Hacker News search", "Coding & tech", "Search tech news", "https://hn.algolia.com/api/v1/search?query={q}&tags=story&hitsPerPage=8"),
    ("hnfront", "Hacker News front page", "Coding & tech", "Top tech news now", "https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=10"),
    ("devto", "DEV articles", "Coding & tech", "Programming articles by tag, like python", "https://dev.to/api/articles?tag={q}&per_page=6"),
    ("dns", "DNS lookup", "Coding & tech", "The addresses of a website name", "https://dns.google/resolve?name={q}"),
    ("rdap", "Domain info", "Coding & tech", "Who registered a domain and when", "https://rdap.org/domain/{q}"),
    ("siteup", "Is it up?", "Coding & tech", "Check if a website answers", "special"),
    ("uuid", "UUID maker", "Coding & tech", "A new random UUID", "https://www.uuidtools.com/api/generate/v4"),
    ("fakeuser", "Fake test user", "Coding & tech", "A made-up person for testing apps", "https://randomuser.me/api/"),
    ("lorem", "Placeholder text", "Coding & tech", "Lorem ipsum filler text", "https://loripsum.net/api/2/short/plaintext"),
    # Games
    ("roblox", "Roblox players", "Games", "Search Roblox usernames", "https://users.roblox.com/v1/users/search?keyword={q}&limit=10"),
    ("mcserver", "Minecraft server", "Games", "Is a Minecraft server online", "https://api.mcsrvstat.us/3/{qp}"),
    ("mcplayer", "Minecraft player", "Games", "A Minecraft player's ID", "https://api.mojang.com/users/profiles/minecraft/{qp}"),
    ("steam", "Steam games", "Games", "Find a game on Steam", "https://steamcommunity.com/actions/SearchApps/{qp}"),
    ("deals", "Game deals", "Games", "Cheapest prices for a PC game", "https://www.cheapshark.com/api/1.0/deals?title={q}&pageSize=6"),
    ("giveaways", "Free game giveaways", "Games", "Free games right now", "https://www.gamerpower.com/api/giveaways?sort-by=date"),
    ("f2p", "Free-to-play games", "Games", "Free games by type, like shooter", "https://www.freetogame.com/api/games?category={q}"),
    ("chesscom", "Chess.com player", "Games", "A Chess.com player's ratings", "https://api.chess.com/pub/player/{qp}/stats"),
    ("lichess", "Lichess player", "Games", "A Lichess player's ratings", "https://lichess.org/api/user/{qp}"),
    ("pokemon", "Pokémon", "Games", "Stats for a Pokémon", "https://pokeapi.co/api/v2/pokemon/{lower}"),
    ("dnd", "D&D spells", "Games", "A Dungeons & Dragons spell, like fireball", "https://www.dnd5eapi.co/api/spells/{lower}"),
    ("mtg", "Magic cards", "Games", "A Magic: The Gathering card", "https://api.scryfall.com/cards/named?fuzzy={q}"),
    ("cards", "Deck of cards", "Games", "Draw 5 random playing cards", "https://deckofcardsapi.com/api/deck/new/draw/?count=5"),
    # Movies, TV & music
    ("tv", "TV shows", "Movies, TV & music", "Find a TV show", "https://api.tvmaze.com/search/shows?q={q}"),
    ("tvtoday", "On TV today", "Movies, TV & music", "TV schedule in Canada today", "https://api.tvmaze.com/schedule?country=CA"),
    ("anime", "Anime", "Movies, TV & music", "Find an anime", "https://api.jikan.moe/v4/anime?q={q}&limit=3&sfw=true"),
    ("manga", "Manga", "Movies, TV & music", "Find a manga", "https://api.jikan.moe/v4/manga?q={q}&limit=3&sfw=true"),
    ("starwars", "Star Wars", "Movies, TV & music", "Star Wars characters", "https://swapi.dev/api/people/?search={q}"),
    ("rickmorty", "Rick and Morty", "Movies, TV & music", "Rick and Morty characters", "https://rickandmortyapi.com/api/character/?name={q}"),
    ("artist", "Music artists", "Movies, TV & music", "Facts about a band or singer", "https://musicbrainz.org/ws/2/artist/?query={q}&fmt=json&limit=3"),
    ("itunes", "Songs & albums", "Movies, TV & music", "Find songs and albums", "https://itunes.apple.com/search?term={q}&limit=6"),
    ("podcasts", "Podcasts", "Movies, TV & music", "Find podcasts", "https://itunes.apple.com/search?term={q}&media=podcast&limit=6"),
    ("art", "Art museum", "Movies, TV & music", "Artworks at the Art Institute of Chicago", "https://api.artic.edu/api/v1/artworks/search?q={q}&limit=5&fields=title,artist_display,date_display,medium_display"),
    ("xkcd", "xkcd comic", "Movies, TV & music", "Today's xkcd comic", "https://xkcd.com/info.0.json"),
    # Sports
    ("nhl", "NHL scores", "Sports", "Today's NHL games", "https://api-web.nhle.com/v1/score/now"),
    ("nhlstand", "NHL standings", "Sports", "NHL standings now", "https://api-web.nhle.com/v1/standings/now"),
    ("mlb", "MLB games", "Sports", "Today's baseball games", "https://statsapi.mlb.com/api/v1/schedule?sportId=1"),
    ("f1", "Formula 1", "Sports", "Latest F1 race results", "https://api.jolpi.ca/ergast/f1/current/last/results.json"),
    ("team", "Sports teams", "Sports", "Facts about a sports team", "https://www.thesportsdb.com/api/v1/json/3/searchteams.php?t={q}"),
    # Food
    ("recipe", "Recipes", "Food", "Find a recipe", "https://www.themealdb.com/api/json/v1/1/search.php?s={q}"),
    ("randommeal", "Random recipe", "Food", "A random recipe idea", "https://www.themealdb.com/api/json/v1/1/random.php"),
    ("food", "Food facts", "Food", "Nutrition facts for a food product", "https://world.openfoodfacts.org/cgi/search.pl?search_terms={q}&search_simple=1&json=1&page_size=3"),
    ("barcode", "Barcode lookup", "Food", "A food product by its barcode number", "https://world.openfoodfacts.org/api/v0/product/{qp}.json"),
    # Animals & fun
    ("dogbreeds", "Dog breeds", "Animals & fun", "All dog breeds", "https://dog.ceo/api/breeds/list/all"),
    ("dogpic", "Random dog", "Animals & fun", "A random dog picture link", "https://dog.ceo/api/breeds/image/random"),
    ("catfact", "Cat facts", "Animals & fun", "A cat fact", "https://catfact.ninja/fact"),
    ("dogfact", "Dog facts", "Animals & fun", "A dog fact", "https://dogapi.dog/api/v2/facts"),
    ("fox", "Random fox", "Animals & fun", "A random fox picture link", "https://randomfox.ca/floof/"),
    ("joke", "Jokes", "Animals & fun", "A random clean joke", "https://v2.jokeapi.dev/joke/Any?safe-mode"),
    ("dadjoke", "Dad jokes", "Animals & fun", "A dad joke", "https://icanhazdadjoke.com/"),
    ("punchline", "Setup & punchline", "Animals & fun", "A joke with a punchline", "https://official-joke-api.appspot.com/random_joke"),
    ("advice", "Advice", "Animals & fun", "A random piece of advice", "https://api.adviceslip.com/advice"),
    ("quote", "Quotes", "Animals & fun", "A random quote", "https://zenquotes.io/api/random"),
    ("bored", "I'm bored", "Animals & fun", "Something to do", "https://bored-api.appbrewery.com/random"),
    ("yesno", "Yes or no", "Animals & fun", "A random yes or no", "https://yesno.wtf/api"),
    ("funfact", "Useless facts", "Animals & fun", "A random fun fact", "https://uselessfacts.jsph.pl/api/v2/facts/random"),
    ("emoji", "Random emoji", "Animals & fun", "A random emoji", "https://emojihub.yurace.pro/api/random"),
    ("agify", "Name age guess", "Animals & fun", "Guess an age from a first name (for fun)", "https://api.agify.io?name={q}"),
]
CONNECTORS = {c[0]: {"id": c[0], "name": c[1], "cat": c[2], "desc": c[3], "url": c[4]} for c in C}
# Connectors that need setting up (listed separately in Settings)
SPECIAL = {
    "gmail": {"id": "gmail", "name": "Gmail", "cat": "Your accounts", "desc": "Read and search your recent emails (@gmail newest, or @gmail what to find)"},
    "cyclone": {"id": "cyclone", "name": "Cyclone", "cat": "Your accounts", "desc": "Fan speeds and temperatures from Cyclone on this PC (@cyclone)"},
    "sources": {"id": "sources", "name": "My sources", "cat": "Your accounts", "desc": "The links and notes you added under Sources"},
}


def catalog() -> list[dict]:
    return list(SPECIAL.values()) + list(CONNECTORS.values())


def _fill(url: str, q: str) -> str:
    now = dt.date.today()
    return (url.replace("{qp}", quote(q.strip().replace(" ", "_") if "wikipedia" in url else q.strip(), safe=""))
            .replace("{lower}", quote(q.strip().lower().replace(" ", "-"), safe=""))
            .replace("{q}", quote(q.strip(), safe=""))
            .replace("{year}", str(now.year)).replace("{mm}", f"{now.month:02d}").replace("{dd}", f"{now.day:02d}"))


async def _get(cl, url, **kw):
    r = await cl.get(url, headers={**UA, **kw.pop("headers", {})}, follow_redirects=True, **kw)
    ct = r.headers.get("content-type", "")
    if r.status_code >= 400:
        raise RuntimeError(f"the service answered {r.status_code}")
    if "json" in ct or r.text[:1] in "[{":
        try:
            return r.json()
        except Exception:
            pass
    return r.text


async def _place(cl, q):
    d = await _get(cl, f"https://geocoding-api.open-meteo.com/v1/search?name={quote(q)}&count=1")
    res = (d or {}).get("results") or []
    if not res:
        raise RuntimeError(f"couldn't find a place called {q}")
    return res[0]


def moon_phase(day: dt.date | None = None) -> dict:
    day = day or dt.date.today()
    days = (dt.datetime(day.year, day.month, day.day) - dt.datetime(2000, 1, 6, 18, 14)).total_seconds() / 86400
    age = days % 29.530588853
    names = ["New moon", "Waxing crescent", "First quarter", "Waxing gibbous", "Full moon", "Waning gibbous",
             "Last quarter", "Waning crescent"]
    idx = int((age / 29.530588853) * 8 + 0.5) % 8
    lit = round((1 - math.cos(2 * math.pi * age / 29.530588853)) / 2 * 100)
    return {"date": str(day), "phase": names[idx], "age_days": round(age, 1), "lit_percent": lit}


async def run_connector(cid: str, q: str) -> tuple[str, str]:
    """(title, text for the AI). Raises RuntimeError with a friendly reason."""
    c = CONNECTORS.get(cid)
    if not c:
        raise RuntimeError(f"there's no connector called @{cid}")
    q = (q or "").strip()
    needs_q = any(t in c["url"] for t in ("{q}", "{qp}", "{lower}")) or cid in ("weather", "air", "sun", "translate", "siteup")
    if needs_q and not q:
        raise RuntimeError(f"@{cid} needs something after it, for example: @{cid} {c['desc'].split(',')[0][:30].lower()}")
    async with httpx.AsyncClient(timeout=20) as cl:
        if cid == "weather":
            p = await _place(cl, q)
            d = await _get(cl, "https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&current=temperature_2m,"
                               "apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m"
                               "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code,uv_index_max"
                               "&forecast_days=3&timezone=auto" % (p["latitude"], p["longitude"]))
            return f"Weather in {p['name']}, {p.get('country', '')}", _compact({"place": p.get("name"), "region": p.get("admin1"), **d}) \
                + "\n(weather_code: 0 clear, 1-3 cloudy, 45-48 fog, 51-67 drizzle/rain, 71-77 snow, 80-82 showers, 95-99 thunder)"
        if cid == "air":
            p = await _place(cl, q)
            d = await _get(cl, "https://air-quality-api.open-meteo.com/v1/air-quality?latitude=%s&longitude=%s"
                               "&current=us_aqi,pm2_5,pm10,ozone,uv_index&timezone=auto" % (p["latitude"], p["longitude"]))
            return f"Air quality in {p['name']}", _compact(d)
        if cid == "sun":
            p = await _place(cl, q)
            d = await _get(cl, "https://api.sunrise-sunset.org/json?lat=%s&lng=%s&formatted=0&tzid=%s"
                               % (p["latitude"], p["longitude"], quote(p.get("timezone") or "UTC")))
            return f"Sunrise and sunset in {p['name']}", _compact(d)
        if cid == "moon":
            return "Moon phase", _compact(moon_phase())
        if cid == "translate":
            text, _, lang = q.rpartition("|") if "|" in q else (q, "", "fr")
            d = await _get(cl, f"https://api.mymemory.translated.net/get?q={quote(text.strip())}&langpair=en|{quote(lang.strip() or 'fr')}")
            return f"Translation to {lang.strip() or 'fr'}", _compact((d or {}).get("responseData") or d)
        if cid == "siteup":
            url = q if q.startswith("http") else "https://" + q
            if not public_url(url):
                raise RuntimeError("that isn't a public website address")
            t0 = time.time()
            try:
                r = await cl.get(url, headers=UA, follow_redirects=True)
                return f"Is {q} up?", f"{url} answered {r.status_code} in {round((time.time() - t0) * 1000)} ms."
            except httpx.HTTPError as e:
                return f"Is {q} up?", f"{url} did not answer ({type(e).__name__})."
        extra = {"headers": {"Accept": "application/json"}} if cid == "dadjoke" else {}
        data = await _get(cl, _fill(c["url"], q), **extra)
    if isinstance(data, str) and "<" in data[:200]:
        data = re.sub(r"<[^>]+>", " ", data)
        data = re.sub(r"\s+", " ", data)
    return c["name"] + (f": {q}" if q else ""), _compact(data)


MENTION = re.compile(r"^\s*@([a-z0-9]+)\b[\s:,-]*(.*)$", re.I | re.S)


def parse_mention(text: str) -> tuple[str, str] | None:
    m = MENTION.match(text or "")
    if not m:
        return None
    cid = m.group(1).lower()
    if cid in CONNECTORS or cid in SPECIAL:
        return cid, m.group(2).strip()
    return None


# ------------------------------------------------------------------ Gmail (IMAP with an app password)
def _dec(s) -> str:
    try:
        return str(email.header.make_header(email.header.decode_header(s or "")))
    except Exception:
        return str(s or "")


def _body(msg) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition") or ""):
                try:
                    return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                except Exception:
                    continue
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                try:
                    h = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))
                except Exception:
                    continue
        return ""
    try:
        return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", "replace")
    except Exception:
        return str(msg.get_payload())


def gmail_fetch(user: str, app_pw: str, query: str = "", n: int = 8) -> list[dict]:
    """Read only. Never sends, deletes or marks anything (opens the inbox read-only)."""
    if not user or not app_pw:
        raise RuntimeError("Gmail isn't connected. Add your address and an app password in Settings, Connectors.")
    try:
        M = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=25)
        M.login(user, app_pw.replace(" ", ""))
    except imaplib.IMAP4.error:
        raise RuntimeError("Gmail refused the login. Use an app password (not your normal password).")
    except OSError as e:
        raise RuntimeError(f"Couldn't reach Gmail ({type(e).__name__}).")
    try:
        M.select("INBOX", readonly=True)
        if query and query.lower() not in ("newest", "latest", "recent", "new"):
            typ, data = M.search(None, "X-GM-RAW", '"' + query.replace('"', "") + '"')
        else:
            typ, data = M.search(None, "ALL")
        ids = (data[0] or b"").split()[-n:][::-1]
        out = []
        for i in ids:
            typ, md = M.fetch(i, "(BODY.PEEK[])")
            msg = email.message_from_bytes(md[0][1])
            out.append({"from": _dec(msg.get("From")), "subject": _dec(msg.get("Subject")), "date": msg.get("Date"),
                        "text": re.sub(r"\s+", " ", _body(msg))[:600]})
        return out
    finally:
        try:
            M.logout()
        except Exception:
            pass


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


# ------------------------------------------------------------------ the AI BIOS (Admin)
BIOS_FIELDS = {
    "num_ctx": ("Memory (context) in tokens", int, 512, 131072),
    "temperature": ("Creativity (temperature)", float, 0, 2),
    "top_p": ("Top P", float, 0, 1),
    "top_k": ("Top K", int, 1, 500),
    "repeat_penalty": ("Repeat penalty", float, 0.5, 2),
    "num_predict": ("Longest answer (tokens, -1 = no limit)", int, -1, 65536),
    "num_gpu": ("Layers on the graphics card (-1 = automatic)", int, -1, 999),
    "seed": ("Seed (0 = random)", int, 0, 2 ** 31 - 1),
}


def bios_clean(b: dict) -> dict:
    out = {}
    for k, (_, typ, lo, hi) in BIOS_FIELDS.items():
        v = b.get(k)
        if v in (None, ""):
            continue
        try:
            v = typ(v)
        except Exception:
            continue
        v = max(lo, min(hi, v))
        if k == "num_gpu" and v == -1:
            continue
        if k == "seed" and v == 0:
            continue
        out[k] = v
    sp = str(b.get("system_extra") or "").strip()[:4000]
    if sp:
        out["system_extra"] = sp
    if b.get("show_raw"):
        out["show_raw"] = True
    return out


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
