"""Job-alert emails (Tier A), read from a mailbox over IMAP.

Sites behind a login (LinkedIn, JobsDB, CTgoodjobs, 104, …) email new matching
jobs to anyone who subscribes with their own account. This source reads those
alert emails from a mailbox: read-only (messages are never marked read, moved
or deleted), only the last few days, and splits each email into one item per
job link, so a digest of ten jobs becomes ten jobs.

Settings: ``imap_host``, ``imap_port`` (993), ``imap_user``, ``imap_password``
(a secret, kept in config.toml; for Gmail an App Password), ``imap_folder``
("INBOX"), ``imap_days`` (3). The standard library's imaplib does the work.
"""

from __future__ import annotations

import email
import email.policy
import hashlib
import imaplib
import re
import socket
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any, Iterator

from ..models import RawItem
from .base import Collector, CollectorError, FetchContext, HttpClient
from .registry import register

MAX_EMAILS = 50
MAX_JOBS_PER_EMAIL = 25
_URL = re.compile(r"https?://[^\s<>()\"']+")
# Links that point at a single job on common job sites (tracking links included).
_JOB_LINK = re.compile(r"/jobs?/|/job-|/view/|/position|/vacanc|/career|/opening|[?&](?:jk|jobid|job_id|jid)=|/j/",
                       re.I)
_NOT_A_JOB = re.compile(r"unsubscribe|preferences|settings|privacy|help|login|signin|alerts?/manage", re.I)


class _HtmlText(HTMLParser):
    """An HTML email as text, each link written as "text <url>"."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._href: str | None = None
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "head"):
            self._skip += 1
        elif tag == "a":
            self._href = dict(attrs).get("href")
        elif tag in ("br", "p", "div", "tr", "li", "table", "h1", "h2", "h3", "h4"):
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head") and self._skip:
            self._skip -= 1
        elif tag == "a" and self._href:
            if self._href.startswith("http"):
                self.out.append(f" <{self._href}>")
            self._href = None
        elif tag in ("p", "div", "tr", "li", "table"):
            self.out.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.out.append(data)

    def text(self) -> str:
        return "".join(self.out)


def email_text(msg: email.message.Message) -> str:
    """The readable body: the plain-text part, else the HTML part as text."""
    plain = html = None
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        try:
            body = part.get_content()
        except (LookupError, ValueError):
            body = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
        if part.get_content_type() == "text/plain" and plain is None:
            plain = body
        elif part.get_content_type() == "text/html" and html is None:
            html = body
    if html is not None and (plain is None or len(_URL.findall(plain)) < len(_URL.findall(html)) // 2):
        p = _HtmlText()
        p.feed(html)
        return p.text()
    return plain or ""


def split_jobs(text: str) -> list[tuple[str, str | None]]:
    """(text, link) for each job in an alert email: the few lines before each
    job link. One item for the whole email when it has no job links."""
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    jobs: list[tuple[str, str | None]] = []
    start = 0
    for i, ln in enumerate(lines):
        links = [u.rstrip(".,;") for u in _URL.findall(ln)]
        link = next((u for u in links if _JOB_LINK.search(u) and not _NOT_A_JOB.search(u)), None)
        if not link:
            continue
        block = lines[max(start, i - 4):i + 1]
        body = "\n".join(_URL.sub("", b).replace("<>", "").strip() for b in block).strip()
        if body and link not in (j[1] for j in jobs):
            jobs.append((body, link))
        start = i + 1
        if len(jobs) >= MAX_JOBS_PER_EMAIL:
            break
    if not jobs:
        whole = "\n".join(lines)[:6000]
        return [(whole, None)] if whole else []
    return jobs


@register("imap")
class ImapCollector(Collector):
    type = "imap"

    def __init__(self, *, name: str, tier: str, config: dict[str, Any], http: HttpClient):
        self.name = name
        self.tier = tier
        self.config = config
        self.http = http

    def _connect(self):
        c = self.config
        host, user, pw = c.get("imap_host"), c.get("imap_user"), c.get("imap_password")
        if not (host and user and pw):
            raise CollectorError("set the mailbox address, user and password for job-alert emails")
        try:
            box = imaplib.IMAP4_SSL(host, int(c.get("imap_port") or 993), timeout=30)
            box.login(user, pw)
        except (imaplib.IMAP4.error, OSError, socket.timeout) as e:
            raise CollectorError(f"couldn't log in to the mailbox: {type(e).__name__}: {str(e)[:150]}") from e
        return box

    def fetch(self, ctx: FetchContext) -> Iterator[RawItem]:
        days = max(1, int(self.config.get("imap_days") or 3))
        since = max(ctx.since or ctx.now - timedelta(days=days), ctx.now - timedelta(days=days))
        box = self._connect()
        try:
            status, _ = box.select(self.config.get("imap_folder") or "INBOX", readonly=True)
            if status != "OK":
                raise CollectorError(f"no mailbox folder {self.config.get('imap_folder') or 'INBOX'!r}")
            status, data = box.search(None, "SINCE", since.strftime("%d-%b-%Y"))
            if status != "OK":
                raise CollectorError("the mailbox search failed")
            ids = (data[0] or b"").split()[-MAX_EMAILS:]
            for num in reversed(ids):                      # newest first
                status, parts = box.fetch(num, "(BODY.PEEK[])")   # PEEK: never marks it read
                raw = next((p[1] for p in parts or [] if isinstance(p, tuple)), None)
                if status != "OK" or not raw:
                    continue
                yield from self._items(email.message_from_bytes(raw, policy=email.policy.default), since)
        finally:
            try:
                box.logout()
            except Exception:  # noqa: BLE001
                pass

    def _items(self, msg, since: datetime) -> Iterator[RawItem]:
        try:
            when = parsedate_to_datetime(msg["date"]) if msg["date"] else None
        except (TypeError, ValueError):
            when = None
        if when is not None and when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if when is not None and when <= since:
            return
        subject = str(msg["subject"] or "").strip()
        mid = str(msg["message-id"] or subject)
        for i, (text, link) in enumerate(split_jobs(email_text(msg))):
            body = text if link else f"{subject}\n{text}"
            ext = hashlib.sha1(f"{mid}|{link or i}".encode()).hexdigest()[:16]
            yield RawItem(source=self.name, external_id=ext, raw_text=body, url=link, posted_at=when)
