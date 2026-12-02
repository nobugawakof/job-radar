"""Turn a plain site URL into a source definition.

Lets the config list sites as simple URL arrays (``en = [...]``, ``cn = [...]``)
instead of verbose ``[[sources]]`` blocks. Known sites map to the right
collector automatically; unknown ones fall back to RSS (if the URL looks like a
feed) or best-effort scraping. Sites with no usable free access are skipped with
a clear warning.
"""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any
import urllib.parse
from urllib.parse import urlparse

log = logging.getLogger("jobradar.sites")

# Sites with no viable free access (JavaScript-rendered + login/anti-bot walls).
UNSUPPORTED = {
    "zhipin.com": "BOSS直聘", "lagou.com": "拉勾", "liepin.com": "猎聘",
    "zhaopin.com": "智联招聘", "bossjob.us": "Bossjob", "weibo.com": "Weibo",
    "linkedin.com": "LinkedIn",
}


def _parse(url: str) -> tuple[str, str, str]:
    """Return (host, base-domain, path) for a URL or bare domain."""
    u = url.strip()
    if "://" not in u:
        u = "https://" + u
    p = urlparse(u)
    host = (p.netloc or "").lower().split("@")[-1].split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    base = ".".join(parts[-2:]) if len(parts) >= 2 else host
    return host, base, p.path or ""


def _slug(path: str, prefix: str) -> str | None:
    m = re.search(re.escape(prefix) + r"/([^/?#]+)", path)
    return m.group(1) if m else None


def _safe_name(host: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", host).strip("-")[:24] or "site"


def _resolve_one(host: str, base: str, path: str, raw: str, quiet: bool = False) -> list[dict[str, Any]]:
    if host == "news.ycombinator.com" or base == "ycombinator.com":
        return [{"name": "hackernews", "type": "hn", "tier": "A", "classifier_prior": 1.0}]

    if base == "v2ex.com":
        node = _slug(path, "/go")
        if node:
            return [{"name": f"v2ex-{node}", "type": "rss", "tier": "A",
                     "url": f"https://www.v2ex.com/feed/{node}.xml"}]
        return [
            {"name": "v2ex-jobs", "type": "rss", "tier": "A",
             "url": "https://www.v2ex.com/feed/jobs.xml"},
            {"name": "v2ex-remote", "type": "rss", "tier": "A",
             "url": "https://www.v2ex.com/feed/remote.xml"},
        ]

    if base == "ruby-china.org":
        return [{"name": "ruby-china", "type": "rss", "tier": "A",
                 "url": "https://ruby-china.org/topics/feed"}]

    if base == "weworkremotely.com":
        return [{"name": "weworkremotely", "type": "rss", "tier": "A",
                 "url": "https://weworkremotely.com/categories/remote-programming-jobs.rss"}]

    if base == "reddit.com":
        # Use the subreddit's public RSS feed — no OAuth app / client_id /
        # secret needed. (Reddit now gates API-app creation behind a developer
        # registration; the RSS feed sidesteps that entirely.) For the full
        # Data API instead, add an explicit [[sources]] block of type "reddit".
        sub = _slug(path, "/r") or "forhire"
        # Reddit rate-limits bursts of unauthenticated RSS hits (429). Space
        # requests to reddit.com well apart so several subreddits can coexist.
        return [{"name": f"reddit-{sub}", "type": "rss", "tier": "A",
                 "request_interval_s": 15.0,
                 "url": f"https://www.reddit.com/r/{sub}/new/.rss"}]

    if base in ("t.me", "telegram.me", "telegram.dog"):
        # t.me/<channel>, t.me/s/<channel> (web preview), not invite links.
        parts = [p for p in path.split("/") if p]
        if parts and parts[0] == "s":
            parts = parts[1:]
        name = parts[0] if parts else ""
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,31}", name) and name.lower() not in ("joinchat", "addstickers"):
            return [{"name": f"tg-{name.lower()}", "type": "telegram", "tier": "A", "channel": name}]
        if not quiet:
            log.warning("skipping %s — only public channel links (t.me/<channel>) can be read", raw)
        return []

    if base == "douban.com":
        # Only public group pages; the rest of Douban needs a login.
        m = re.search(r"/group/([A-Za-z0-9_-]+)", path)
        if not m or m.group(1) in ("topic", "explore", "search"):
            if not quiet:
                log.warning("skipping %s — only Douban group links (douban.com/group/<id>) can be read", raw)
            return []
        gid = m.group(1)
        return [{"name": f"douban-{gid.lower()}", "type": "listing", "tier": "B",
                 "url": f"https://www.douban.com/group/{gid}/discussion",
                 "link_pattern": r"^/group/topic/\d+/?$", "max_posts": 10}]

    if host == "tieba.baidu.com":
        kw = urllib.parse.parse_qs(urllib.parse.urlparse(raw if "://" in raw else "https://" + raw).query).get("kw", [""])[0]
        if not kw:
            if not quiet:
                log.warning("skipping %s — use a forum link like tieba.baidu.com/f?kw=<name>", raw)
            return []
        slug = _safe_name(kw)   # a Chinese forum name has no ASCII: use a stable short hash instead
        if slug == "site":
            slug = hashlib.sha1(kw.encode()).hexdigest()[:10]
        return [{"name": "tieba-" + slug,
                 "type": "listing", "tier": "B",
                 "url": "https://tieba.baidu.com/f?" + urllib.parse.urlencode({"kw": kw}),
                 "link_pattern": r"^/p/\d+$", "max_posts": 10}]

    if base == "ptt.cc":
        # Taiwan's PTT boards have public Atom feeds; Soft_Job is the software job board.
        board = _slug(path, "/bbs") or "Soft_Job"
        return [{"name": f"ptt-{board.lower()}", "type": "rss", "tier": "A",
                 "url": f"https://www.ptt.cc/atom/{board}.xml"}]

    # Sites with no feed: read the list page, then each post (Tier B, best effort).
    listing_sites = {"eleduck.com": ("eleduck", "https://eleduck.com/"),
                     "proginn.com": ("proginn", "https://www.proginn.com/"),
                     "codemart.com": ("codemart", "https://codemart.com/projects")}
    if base in listing_sites:
        name, home = listing_sites[base]
        url = raw if "://" in raw else "https://" + raw
        return [{"name": name, "type": "listing", "tier": "B",
                 "url": url if path.strip("/") else home}]

    if base in ("x.com", "twitter.com"):
        # x.com/search?q=… → those search terms; x.com/<account> → that account's posts.
        u = urllib.parse.urlparse(raw if "://" in raw else "https://" + raw)
        q = urllib.parse.parse_qs(u.query).get("q", [""])[0].strip()
        parts = [p for p in path.split("/") if p]
        if not q and len(parts) == 1 and re.fullmatch(r"[A-Za-z0-9_]{1,15}", parts[0]) and parts[0].lower() not in (
                "home", "explore", "search", "i", "settings", "messages", "notifications", "login", "signup"):
            q = f"from:{parts[0]}"
        if not q:
            return [{"name": "x", "type": "twitter", "tier": "A"}]
        slug = _safe_name(q.lower())
        if len(slug) < 4 or not q.isascii():
            slug = hashlib.sha1(q.encode()).hexdigest()[:10]
        if "is:retweet" not in q:
            q += " -is:retweet"
        return [{"name": f"x-{slug}"[:30], "type": "twitter", "tier": "A", "query": q}]

    if base in ("bsky.app", "bsky.social"):
        return [{"name": "bluesky", "type": "bluesky", "tier": "A", "query": "hiring remote"}]

    # Generic: a feed-looking URL becomes an RSS source; anything else is a
    # best-effort scrape (Tier B — auto-disables if it breaks/returns nothing).
    low = raw.lower()
    url = raw if "://" in raw else "https://" + raw
    if any(low.endswith(ext) for ext in (".rss", ".xml", ".atom")) or "/feed" in low or "rss" in low:
        return [{"name": _safe_name(host), "type": "rss", "tier": "A", "url": url}]
    return [{"name": _safe_name(host), "type": "scrape", "tier": "B", "url": url}]


def _resolve_text(raw: str, *, quiet: bool = False) -> tuple[list[dict[str, Any]], str]:
    """Sources for one link, and why there are none (when there are none)."""
    text = str(raw).strip()
    if re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{3,31}", text):  # "@remote_jobs" = a Telegram channel
        text = "t.me/" + text[1:]
    host, base, path = _parse(text)
    if base in UNSUPPORTED or host in UNSUPPORTED:
        name = UNSUPPORTED.get(base) or UNSUPPORTED.get(host)
        if not quiet:
            log.warning("skipping %s — %s is not supported (JavaScript/login-walled; "
                        "no free way to read its job posts)", raw, name)
        return [], f"{name} can't be read: its job pages need a login or JavaScript."
    if not host or "." not in host:
        return [], "Not a link. Paste a web address (https://…), a Telegram channel (t.me/name or @name) or a feed."
    found = _resolve_one(host, base, path, text, quiet)
    if not found and base in ("t.me", "telegram.me", "telegram.dog"):
        return [], "Only public channel links can be read (t.me/name), not invite links."
    if not found and base == "douban.com":
        return [], "Only Douban group links can be read (douban.com/group/<id>); the rest needs a login."
    if not found and host == "tieba.baidu.com":
        return [], "Use a Tieba forum link, like tieba.baidu.com/f?kw=远程工作."
    return found, ""


def describe(raw: str) -> dict[str, Any]:
    """What Job Radar will do with one link, for the dashboard's list."""
    sources, problem = _resolve_text(raw, quiet=True)
    out: dict[str, Any] = {"input": str(raw).strip(), "ok": bool(sources), "kind": "", "detail": problem,
                           "names": [s["name"] for s in sources]}
    if not sources:
        out["kind"] = "Can't be read"
        return out
    s = sources[0]
    name, typ = s["name"], s["type"]
    if typ == "hn":
        out.update(kind="Hacker News", detail="The monthly “Who is hiring?” thread.")
    elif typ == "telegram":
        out.update(kind="Telegram channel", detail="@" + s["channel"])
    elif typ == "twitter":
        q = s.get("query") or "(hiring OR \"we're hiring\") (developer OR engineer) -is:retweet"
        out.update(kind="X (Twitter)", detail="Searches: " + q)
    elif typ == "bluesky":
        out.update(kind="Bluesky", detail="Searches “" + s.get("query", "") + "”.")
    elif name.startswith("v2ex-"):
        nodes = [n[5:] for n in out["names"]]
        out.update(kind="V2EX", detail=("Nodes " + " and ".join(nodes) if len(nodes) > 1 else "Node " + nodes[0])
                   + (", read as feeds." if len(nodes) > 1 else ", read as a feed."))
    elif name.startswith("reddit-"):
        out.update(kind="Reddit", detail="r/" + name[7:] + ", read as a feed.")
    elif name == "weworkremotely":
        out.update(kind="We Work Remotely", detail="Remote programming jobs feed.")
    elif name == "ruby-china":
        out.update(kind="Ruby China", detail="Topics feed.")
    elif name.startswith("ptt-"):
        out.update(kind="PTT", detail="Board " + name[4:] + ", read as a feed.")
    elif typ == "listing":
        label = {"eleduck": "电鸭 Eleduck", "proginn": "程序员客栈 Proginn", "codemart": "码市 Codemart"}.get(
            name, "豆瓣小组 Douban group" if name.startswith("douban-") else "百度贴吧 Tieba" if name.startswith("tieba-")
            else "Web page")
        out.update(kind=label, detail="Best effort: reads the newest posts from its list page.")
    elif typ == "rss":
        out.update(kind="Feed", detail="RSS/Atom feed: reliable.")
    else:
        out.update(kind="Web page", detail="Read on a best-effort basis; switched off automatically if it keeps failing.")
    return out


def resolve(urls: list[str]) -> list[dict[str, Any]]:
    """Resolve a list of site URLs into source definitions, de-duplicated."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in urls:
        if not raw or not str(raw).strip():
            continue
        for src in _resolve_text(str(raw))[0]:
            if src["name"] in seen:
                continue
            seen.add(src["name"])
            out.append(src)
    return out
