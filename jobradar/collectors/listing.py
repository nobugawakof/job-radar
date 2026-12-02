"""Listing-page collector (Tier B): a site's list of posts, then each post.

For sites with no feed or API (电鸭 Eleduck, 程序员客栈 Proginn, 码市 Codemart),
this opens the list page, picks the links that look like single posts
(``link_pattern``, or a generic "/posts/<id>"-style guess), and reads up to
``max_posts`` of them. It needs pages rendered on the server: a page built by
JavaScript has no post links, and the source fails with a clear message (then
auto-disables like any Tier B source).

Like the scrape collector it follows robots.txt, fetches at the shared polite
rate with an honest User-Agent, and never logs in or solves challenges.
"""

from __future__ import annotations

import hashlib
import re
import urllib.parse
from html.parser import HTMLParser
from typing import Any, Iterator

from ..models import RawItem
from .base import Collector, CollectorError, FetchContext, HttpClient, SourceBlocked
from .registry import register
from .scrape import robots_allows, robots_parser

MAX_POSTS = 10
MAX_CHARS = 6000
# Paths that usually mean "one post / project / job".
DEFAULT_LINK_PATTERN = (r"/(?:posts?|p|o|projects?|outsource|jobs?|topics?|t|threads?|articles?|a)"
                        r"/[A-Za-z0-9_-]{3,}/?$")
_SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg"}


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)

    def handle_comment(self, data):
        if "<a" in data:           # some sites (Tieba) put the real list in an HTML comment
            inner = _Links()
            inner.feed(data)
            self.hrefs.extend(inner.hrefs)


class _Text(HTMLParser):
    """Title and readable text of one post page (prefers <article>/<main>)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.h1 = ""
        self._in_title = self._in_h1 = False
        self._skip = 0
        self._main = 0
        self.all: list[str] = []
        self.main: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._skip += 1
        elif tag in ("article", "main"):
            self._main += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "h1":
            self._in_h1 = True
        if tag in ("br", "p", "div", "li", "h1", "h2", "h3", "tr"):
            self._add("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP and self._skip:
            self._skip -= 1
        elif tag in ("article", "main") and self._main:
            self._main -= 1
        elif tag == "title":
            self._in_title = False
        elif tag == "h1":
            self._in_h1 = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_h1:
            self.h1 += data
        if not self._skip:
            self._add(data)

    def _add(self, s):
        self.all.append(s)
        if self._main:
            self.main.append(s)

    def text(self) -> str:
        raw = "".join(self.main) if len("".join(self.main).strip()) > 80 else "".join(self.all)
        lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in raw.splitlines()]
        return "\n".join(ln for ln in lines if ln)[:MAX_CHARS]


# Pages a site serves instead of content when it wants a human (CAPTCHA, JS
# challenge). Job Radar never tries to pass them; it stops reading that site.
_CHALLENGE = re.compile(
    r"验证码|点击验证|安全验证|人机验证|滑动验证|请完成验证|完成验证后|访问验证|异常访问|环境异常|"
    r"captcha|are you a robot|verify you are human|just a moment|checking your browser|"
    r"cf-challenge|cf_chl_|challenge-platform|access denied|unusual traffic", re.I)


def is_challenge(html: str) -> bool:
    """Is this a bot-check page rather than real content? Judged on the page's
    visible text, which is short on such pages."""
    _, text = read_post(html)
    return bool(_CHALLENGE.search(text[:1500]) or _CHALLENGE.search(html[:3000])) and len(text) < 1500


def post_links(html: str, base_url: str, pattern: str, limit: int = MAX_POSTS) -> list[str]:
    """Absolute links to single posts on the same site, in page order, unique."""
    p = _Links()
    p.feed(html)
    host = urllib.parse.urlparse(base_url).netloc.lower().removeprefix("www.")
    try:
        rx = re.compile(pattern)
    except re.error as e:
        raise CollectorError(f"link_pattern isn't a valid regular expression: {e}") from e
    out: list[str] = []
    for href in p.hrefs:
        url = urllib.parse.urljoin(base_url, href.strip()).split("#")[0]
        u = urllib.parse.urlparse(url)
        if u.scheme != "https" or u.netloc.lower().removeprefix("www.") != host:
            continue
        if rx.search(u.path) and url not in out:
            out.append(url)
        if len(out) >= limit:
            break
    return out


def read_post(html: str) -> tuple[str, str]:
    """(title, text) of one post page."""
    t = _Text()
    t.feed(html)
    title = (t.h1 or t.title).strip()
    title = re.split(r"\s+[-|_–—]\s+", title)[0].strip() if title else ""   # "Post - Site" → "Post"
    return title, t.text()


# Sites that only show posts after a login (or in their app): a forwarded link
# to them is refused straight away instead of fetching a login screen.
LOGIN_ONLY = ("weibo.com", "weibo.cn", "douyin.com", "iesdouyin.com", "kuaishou.com", "xiaohongshu.com",
              "xhslink.com", "zhihu.com", "zhipin.com", "liepin.com", "lagou.com", "zhaopin.com",
              "linkedin.com", "lnkd.in", "maimai.cn", "facebook.com", "instagram.com", "threads.net",
              "tiktok.com", "qq.com")
PUBLIC_EXCEPTIONS = ("mp.weixin.qq.com",)      # WeChat 公众号 articles are public pages


class LinkError(Exception):
    """A forwarded link that can't be read (the message is shown to the user)."""


def read_link(url: str, user_agent: str, http: HttpClient | None = None) -> tuple[str, str]:
    """(title, text) of one public page a person forwarded to the bot. This is a
    single fetch the person asked for, like opening the link themselves: it
    never logs in and never tries to pass a bot check."""
    u = urllib.parse.urlparse(url)
    host = u.netloc.lower().split("@")[-1].split(":")[0]
    if u.scheme != "https":
        raise LinkError("only https:// links")
    if not host.endswith(PUBLIC_EXCEPTIONS) and any(host == d or host.endswith("." + d) for d in LOGIN_ONLY):
        raise LinkError("that site needs a login")
    http = http or HttpClient(user_agent, request_interval_s=1.0, timeout=15.0)
    try:
        _, body = http.get(url, accept="text/html")
    except CollectorError as e:
        raise LinkError(str(e)[:120]) from e
    html = body.decode("utf-8", "replace")
    if is_challenge(html):
        raise LinkError("the page answered with a bot check")
    title, text = read_post(html)
    if len(text) < 50:
        raise LinkError("no readable text on the page (it may need a login or JavaScript)")
    return title, text


@register("listing")
class ListingCollector(Collector):
    type = "listing"

    def __init__(self, *, name: str, tier: str, config: dict[str, Any], http: HttpClient):
        self.name = name
        self.tier = tier
        self.config = config
        self.http = http
        self.url = config["url"]
        self.pattern = config.get("link_pattern") or DEFAULT_LINK_PATTERN
        self.max_posts = int(config.get("max_posts") or MAX_POSTS)

    def fetch(self, ctx: FetchContext) -> Iterator[RawItem]:
        rp = robots_parser(self.http, self.url)       # read once for the list and every post
        if not robots_allows(self.http, self.url, ctx.user_agent, rp):
            raise SourceBlocked(f"robots.txt disallows {self.url}")
        _, body = self.http.get(self.url, accept="text/html")
        html = body.decode("utf-8", "replace")
        if is_challenge(html):
            raise CollectorError(f"{self.url} answered with a bot check (CAPTCHA), so it can't be read")
        links = post_links(html, self.url, self.pattern, self.max_posts)
        if not links:
            raise CollectorError(f"no post links found on {self.url} (the page may be built by JavaScript)")
        read = challenged = 0
        for url in links:
            if not robots_allows(self.http, url, ctx.user_agent, rp):
                continue
            try:
                _, page = self.http.get(url, accept="text/html")
            except CollectorError:
                continue          # one unreadable post doesn't stop the rest
            page_html = page.decode("utf-8", "replace")
            if is_challenge(page_html):
                challenged += 1
                continue          # a bot check, not a post: never pass it on as a job
            title, text = read_post(page_html)
            if not text:
                continue
            read += 1
            body_text = text if not title or text.startswith(title) else f"{title}\n{text}"
            yield RawItem(source=self.name, external_id=hashlib.sha1(url.encode()).hexdigest()[:16],
                          raw_text=body_text, url=url, title_hint=title or None, posted_at=None)
        if not read:
            why = "it answered with a bot check (CAPTCHA)" if challenged else "no post had readable text"
            raise CollectorError(f"couldn't read any post from {self.url}: {why}")
