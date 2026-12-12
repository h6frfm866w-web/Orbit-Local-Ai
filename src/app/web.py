"""
Nyvorra web access: search the web and read pages.

Two ways to search:
  1. Through Ollama's web search (best results). Needs the free Ollama account Nyvorra Heavy uses.
     The local Ollama server signs the request, so no API key is needed.
  2. Without an account: Nyvorra reads the normal results pages of DuckDuckGo, Mojeek, Brave
     and Yahoo, plus Wikipedia, and uses whichever works.
"""
from __future__ import annotations

import asyncio
import html as htmllib
import json
import re
import time
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, unquote, unquote_plus, urljoin, urlparse

import httpx

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/141.0.0.0 Safari/537.36 Edg/141.0.0.0")
HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-CA,en;q=0.9",
    "Upgrade-Insecure-Requests": "1",
}

# --------------------------------------------------------------------------------------
# A very small HTML tree (enough to pick results out of search pages)
# --------------------------------------------------------------------------------------
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source",
        "track", "wbr"}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: dict | None = None, parent: "Node | None" = None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children: list = []
        self.parent = parent

    def cls(self) -> str:
        return self.attrs.get("class", "") or ""

    def has_class(self, part: str) -> bool:
        return part in self.cls()

    def iter(self):
        stack = [self]
        while stack:
            n = stack.pop()
            yield n
            for c in reversed(n.children):
                if isinstance(c, Node):
                    stack.append(c)

    def find_all(self, tag: str | None = None, cls: str | None = None, **attrs) -> list["Node"]:
        out = []
        for n in self.iter():
            if n is self:
                continue
            if tag and n.tag != tag:
                continue
            if cls and not n.has_class(cls):
                continue
            if any(n.attrs.get(k) != v for k, v in attrs.items()):
                continue
            out.append(n)
        return out

    def find(self, tag: str | None = None, cls: str | None = None, **attrs) -> "Node | None":
        r = self.find_all(tag, cls, **attrs)
        return r[0] if r else None

    def text(self) -> str:
        parts: list[str] = []

        def walk(n: Node):
            for c in n.children:
                if isinstance(c, str):
                    parts.append(c)
                elif c.tag not in ("script", "style", "noscript"):
                    walk(c)
        walk(self)
        return " ".join(" ".join(parts).split())


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = Node(tag, {k: (v or "") for k, v in attrs}, self.cur)
        self.cur.children.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, {k: (v or "") for k, v in attrs}, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        if data:
            self.cur.children.append(data)


def parse_html(text: str) -> Node:
    b = TreeBuilder()
    try:
        b.feed(text)
        b.close()
    except Exception:
        pass
    return b.root


# --------------------------------------------------------------------------------------
# Search engines (no account needed)
# --------------------------------------------------------------------------------------
def _clean(s: str) -> str:
    return " ".join(htmllib.unescape(s or "").split())


def _good_url(u: str) -> bool:
    if not u.startswith(("http://", "https://")):
        return False
    host = urlparse(u).netloc.lower()
    return not any(h in host for h in ("duckduckgo.com", "bing.com/aclick", "search.yahoo.com", "mojeek.com",
                                       "search.brave.com"))


def parse_duckduckgo(page: str) -> list[dict]:
    root = parse_html(page)
    out = []
    for a in root.find_all("a", "result__a"):
        href = a.attrs.get("href", "")
        if href.startswith("//"):
            href = "https:" + href
        if "duckduckgo.com/l/" in href:
            q = parse_qs(urlparse(href).query).get("uddg", [""])[0]
            href = unquote(q) if q else href
        if "duckduckgo.com/y.js" in href or not _good_url(href):
            continue
        body = a.parent
        while body is not None and not body.has_class("result__body") and body.tag != "#root":
            body = body.parent
        snip = ""
        if body is not None:
            s = body.find(None, "result__snippet")
            snip = s.text() if s else ""
        out.append({"title": _clean(a.text()), "url": href, "snippet": _clean(snip)})
    if not out:   # the "lite" page layout
        for a in root.find_all("a", "result-link"):
            href = a.attrs.get("href", "")
            if href.startswith("//"):
                href = "https:" + href
            if "duckduckgo.com/l/" in href:
                q = parse_qs(urlparse(href).query).get("uddg", [""])[0]
                href = unquote(q) if q else href
            if _good_url(href):
                out.append({"title": _clean(a.text()), "url": href, "snippet": ""})
        snippets = [td.text() for td in root.find_all("td", "result-snippet")]
        for r, s in zip(out, snippets):
            r["snippet"] = _clean(s)
    return out


def parse_mojeek(page: str) -> list[dict]:
    root = parse_html(page)
    out = []
    for ul in root.find_all("ul", "results"):
        for li in [c for c in ul.children if isinstance(c, Node) and c.tag == "li"]:
            h2 = li.find("h2")
            a = h2.find("a") if h2 else None
            if not a:
                continue
            href = a.attrs.get("href", "")
            p = li.find("p", "s")
            if _good_url(href):
                out.append({"title": _clean(a.text()), "url": href, "snippet": _clean(p.text() if p else "")})
    return out


def parse_brave(page: str) -> list[dict]:
    root = parse_html(page)
    out = []
    for item in root.find_all(None, None, **{"data-type": "web"}):
        link = None
        for a in item.find_all("a"):
            if a.find(None, "title") is not None and a.attrs.get("href", "").startswith("http"):
                link = a
                break
        if link is None:
            continue
        titles = [n for n in link.find_all(None, "title")]
        title = titles[-1].text() if titles else link.text()
        snip = ""
        for cls in ("snippet-description", "snippet-content", "description"):
            sn = item.find(None, cls)
            if sn is not None:
                snip = sn.text()
                break
        href = link.attrs.get("href", "")
        if _good_url(href):
            out.append({"title": _clean(title), "url": href, "snippet": _clean(snip)})
    return out


def parse_yahoo(page: str) -> list[dict]:
    root = parse_html(page)
    out = []
    for item in root.find_all("div", "relsrch"):
        t = item.find("div", "Title") or item.find("div", "title")
        a = t.find("a") if t else None
        h3 = t.find("h3") if t else None
        if not a:
            continue
        href = a.attrs.get("href", "")
        if "/RU=" in href:
            href = unquote_plus(href.split("/RU=", 1)[1].split("/RK=", 1)[0].split("/RS=", 1)[0])
        tx = item.find("div", "Text") or item.find("div", "compText")
        if _good_url(href) and "bing.com/aclick" not in href:
            out.append({"title": _clean((h3 or a).text()), "url": href, "snippet": _clean(tx.text() if tx else "")})
    return out


ENGINES = {
    "duckduckgo": {"method": "POST", "url": "https://html.duckduckgo.com/html/", "parse": parse_duckduckgo,
                   "data": lambda q: {"q": q, "b": "", "kl": "ca-en"},
                   "headers": {"Referer": "https://html.duckduckgo.com/", "Origin": "https://html.duckduckgo.com"}},
    "duckduckgo-lite": {"method": "POST", "url": "https://lite.duckduckgo.com/lite/", "parse": parse_duckduckgo,
                        "data": lambda q: {"q": q, "kl": "ca-en"},
                        "headers": {"Referer": "https://lite.duckduckgo.com/"}},
    "mojeek": {"method": "GET", "url": "https://www.mojeek.com/search", "parse": parse_mojeek,
               "params": lambda q: {"q": q}},
    "brave": {"method": "GET", "url": "https://search.brave.com/search", "parse": parse_brave,
              "params": lambda q: {"q": q, "source": "web"}},
    "yahoo": {"method": "GET", "url": "https://search.yahoo.com/search", "parse": parse_yahoo,
              "params": lambda q: {"p": q}},
}
DEFAULT_ORDER = ["duckduckgo", "mojeek", "brave", "duckduckgo-lite", "yahoo"]


async def engine_search(cl: httpx.AsyncClient, name: str, query: str, keep_html: bool = False) -> dict:
    e = ENGINES[name]
    t0 = time.time()
    try:
        if e["method"] == "POST":
            r = await cl.post(e["url"], data=e["data"](query), headers={**HEADERS, **e.get("headers", {})})
        else:
            r = await cl.get(e["url"], params=e["params"](query), headers={**HEADERS, **e.get("headers", {})})
        page = r.text
        results = e["parse"](page) if r.status_code == 200 else []
        out = {"engine": name, "status": r.status_code, "results": results, "ms": int((time.time() - t0) * 1000)}
        if keep_html:
            out["html"] = page
        return out
    except Exception as ex:
        return {"engine": name, "status": 0, "results": [], "error": f"{type(ex).__name__}: {ex}"[:200],
                "ms": int((time.time() - t0) * 1000)}


async def wikipedia_search(cl: httpx.AsyncClient, query: str) -> list[dict]:
    try:
        r = await cl.get("https://en.wikipedia.org/w/api.php",
                         params={"action": "query", "list": "search", "srsearch": query, "format": "json",
                                 "srlimit": 3, "utf8": 1},
                         headers={"User-Agent": "OrbitLocalAI/2.0 (personal assistant)"})
        items = r.json().get("query", {}).get("search", [])
    except Exception:
        return []
    out = []
    for it in items:
        title = it.get("title", "")
        snippet = re.sub(r"<[^>]+>", "", it.get("snippet", ""))
        out.append({"title": title + " - Wikipedia",
                    "url": "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_")),
                    "snippet": _clean(snippet)})
    return out


# --------------------------------------------------------------------------------------
# Reading pages
# --------------------------------------------------------------------------------------
SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form", "iframe", "button",
        "select", "template", "canvas", "figure"}
BLOCKS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "pre", "td", "th", "blockquote", "dd", "dt", "figcaption"}


def page_text(page: str, limit: int = 6000) -> tuple[str, str]:
    root = parse_html(page)
    t = root.find("title")
    title = _clean(t.text()) if t else ""
    main = root.find("article") or root.find("main") or root.find("body") or root
    lines: list[str] = []

    def walk(n: Node):
        for c in n.children:
            if isinstance(c, str):
                continue
            if c.tag in SKIP:
                continue
            cl = c.cls().lower()
            if any(w in cl for w in ("cookie", "banner", "sidebar", "menu", "comment", "advert", "footer", "nav")):
                continue
            if c.tag in BLOCKS:
                txt = c.text()
                if len(txt) > 2:
                    lines.append(("## " + txt) if c.tag in ("h1", "h2", "h3") else txt)
            else:
                walk(c)
    walk(main)
    seen, out, total = set(), [], 0
    for ln in lines:
        if ln in seen:
            continue
        seen.add(ln)
        out.append(ln)
        total += len(ln) + 1
        if total > limit:
            break
    text = "\n".join(out)
    if len(text) < 300:
        text = main.text()[:limit]
    return title, text[:limit]


async def fetch_page(cl: httpx.AsyncClient, url: str, limit: int = 6000) -> dict:
    try:
        r = await cl.get(url, headers=HEADERS, follow_redirects=True)
        ctype = r.headers.get("content-type", "")
        if r.status_code != 200:
            return {"url": url, "ok": False, "error": f"HTTP {r.status_code}"}
        if "html" not in ctype and "text" not in ctype:
            return {"url": url, "ok": False, "error": f"not a web page ({ctype.split(';')[0]})"}
        if "html" in ctype:
            title, text = page_text(r.text, limit)
        else:
            title, text = "", r.text[:limit]
        return {"url": str(r.url), "ok": bool(text.strip()), "title": title, "text": text}
    except Exception as ex:
        return {"url": url, "ok": False, "error": f"{type(ex).__name__}"}


# --------------------------------------------------------------------------------------
# Search front door
# --------------------------------------------------------------------------------------
class Web:
    def __init__(self, ollama_host: callable):
        self.ollama_host = ollama_host
        self.order = list(DEFAULT_ORDER)
        self.last_engine = ""

    def prefer(self, working: list[str]) -> None:
        self.order = [e for e in working if e in ENGINES] + [e for e in DEFAULT_ORDER if e not in working]

    async def ollama_search(self, query: str, n: int) -> list[dict] | None:
        """Ollama's own web search (needs the free account Nyvorra Heavy uses). None means unavailable."""
        try:
            async with httpx.AsyncClient(timeout=25) as cl:
                r = await cl.post(self.ollama_host() + "/api/experimental/web_search",
                                  json={"query": query, "max_results": n})
            if r.status_code != 200:
                return None
            res = r.json().get("results") or []
            return [{"title": _clean(x.get("title", "")), "url": x.get("url", ""),
                     "snippet": "", "text": (x.get("content") or "")[:8000]} for x in res if x.get("url")]
        except Exception:
            return None

    async def ollama_fetch(self, url: str, limit: int) -> dict | None:
        try:
            async with httpx.AsyncClient(timeout=25) as cl:
                r = await cl.post(self.ollama_host() + "/api/experimental/web_fetch", json={"url": url})
            if r.status_code != 200:
                return None
            d = r.json()
            text = (d.get("content") or "")[:limit]
            return {"url": url, "ok": bool(text.strip()), "title": _clean(d.get("title", "")), "text": text}
        except Exception:
            return None

    async def search(self, query: str, n: int = 6, use_ollama: bool = True) -> tuple[str, list[dict]]:
        if use_ollama:
            res = await self.ollama_search(query, min(n, 10))
            if res:
                self.last_engine = "ollama"
                return "ollama", res
        async with httpx.AsyncClient(timeout=12, follow_redirects=True, http2=False) as cl:
            for name in self.order:
                r = await engine_search(cl, name, query)
                if len(r["results"]) >= 2:
                    self.last_engine = name
                    return name, r["results"][:n]
            wiki = await wikipedia_search(cl, query)
            if wiki:
                self.last_engine = "wikipedia"
                return "wikipedia", wiki[:n]
        return "", []

    async def read(self, urls: list[str], limit: int, use_ollama: bool = True) -> list[dict]:
        async def one(cl, u):
            if use_ollama:
                got = await self.ollama_fetch(u, limit)
                if got and got.get("ok"):
                    return got
            return await fetch_page(cl, u, limit)
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as cl:
            return list(await asyncio.gather(*(one(cl, u) for u in urls)))

    async def selftest(self, save_dir=None) -> dict:
        """Tries every engine once. Saves the raw pages so search problems can be fixed later."""
        report = {"time": int(time.time()), "engines": {}}
        working = []
        async with httpx.AsyncClient(timeout=12, follow_redirects=True) as cl:
            for name in DEFAULT_ORDER:
                r = await engine_search(cl, name, "Roblox Studio scripting tutorial", keep_html=True)
                page = r.pop("html", "")
                if save_dir is not None and page:
                    try:
                        (save_dir / f"{name}.html").write_text(page[:300000], encoding="utf-8")
                    except Exception:
                        pass
                report["engines"][name] = {"status": r["status"], "results": len(r["results"]), "ms": r["ms"],
                                           "error": r.get("error", ""),
                                           "first": r["results"][0] if r["results"] else None}
                if len(r["results"]) >= 2:
                    working.append(name)
            wiki = await wikipedia_search(cl, "Roblox")
            report["engines"]["wikipedia"] = {"results": len(wiki)}
            page = await fetch_page(cl, "https://en.wikipedia.org/wiki/Roblox", 3000)
            report["read_page"] = {"ok": page.get("ok"), "chars": len(page.get("text", "")),
                                   "error": page.get("error", "")}
        ol = await self.ollama_search("Roblox Studio", 2)
        report["ollama_search"] = {"ok": bool(ol), "results": len(ol or [])}
        report["working"] = working
        if working:
            self.prefer(working)
        return report


URL_RE = re.compile(r"https?://[^\s<>()\"']+[^\s<>()\"'.,;:!?]")


def find_urls(text: str) -> list[str]:
    return list(dict.fromkeys(URL_RE.findall(text or "")))[:3]


def domain(url: str) -> str:
    d = urlparse(url).netloc.lower()
    return d[4:] if d.startswith("www.") else d


NEEDS_WEB = re.compile(
    r"\b(latest|newest|recent|recently|today|tonight|yesterday|this (week|month|year)|right now|currently|"
    r"current|news|update[sd]?|price|cost[s]?|how much|release[sd]?|came out|coming out|score|won|winner|"
    r"weather|forecast|stock|search|look ?up|google|website|site|link|20(2[5-9]|3\d))\b", re.I)


def wants_web(text: str) -> bool:
    return bool(find_urls(text)) or bool(NEEDS_WEB.search(text or ""))
