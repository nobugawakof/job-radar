"""Telegram channel collector (Tier A).

Reads a public Telegram channel's posts, e.g. ``t.me/remote_jobs`` in your
site list. Three ways, tried in order (the web preview needs no login):

1. **Your own Telegram account** (the login auto-apply uses; Telethon). Reads
   any *public* channel's recent history without joining it — the useful
   case, since job channels belong to other people.
2. **The public web preview** (``https://t.me/s/<name>``), which every public
   channel has unless its owner turned it off.
3. **Your bot**, for channels it has been added to (as an admin). The bot
   inbox (:mod:`jobradar.delivery.inbox`) files those posts as they arrive;
   this collector reads them back.

If neither is available the source fails with a message saying what to set up.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from ..models import RawItem
from .base import Collector, CollectorError, FetchContext, HttpClient
from .registry import register

log = logging.getLogger("jobradar.collectors.telegram")
MAX_MESSAGES = 200


def _account_messages(cfg: dict[str, Any], channel: str, since: datetime | None,
                      limit: int = MAX_MESSAGES) -> list[tuple[int, datetime, str]] | None:
    """Recent posts of a public channel through your own account, newest
    first, stopping at ``since``. None if the account isn't set up/logged in."""
    api_id, api_hash = cfg.get("telegram_api_id"), cfg.get("telegram_api_hash")
    session = str(cfg.get("telegram_session_path") or "")
    if not (api_id and api_hash and session):
        return None
    if not Path(session if session.endswith(".session") else session + ".session").exists():
        return None
    from ..tgclient import ACCOUNT_LOCK, LoopThread, TelethonMissing, make_client

    if not ACCOUNT_LOCK.acquire(timeout=120):
        raise CollectorError("your Telegram account is busy; this channel will be read next check")
    runner = LoopThread("tg-channel")
    client = None
    try:
        try:
            client = make_client(runner, session, api_id, api_hash)
        except TelethonMissing:
            return None
        runner.call(lambda: client.connect(), 30)
        if not runner.call(lambda: client.is_user_authorized(), 15):
            return None

        async def read():
            out = []
            async for m in client.iter_messages(channel, limit=limit):
                if since and m.date and m.date <= since:
                    break
                text = (getattr(m, "message", None) or "").strip()
                if text:
                    out.append((int(m.id), m.date, text))
            return out

        return runner.call(read, 90)
    except TimeoutError as e:
        raise CollectorError(f"Telegram didn't answer in time reading @{channel}") from e
    except CollectorError:
        raise
    except Exception as e:  # noqa: BLE001 - Telethon errors: private/unknown channel, flood wait…
        name = type(e).__name__
        if name in ("UsernameInvalidError", "UsernameNotOccupiedError", "ValueError", "ChannelPrivateError"):
            raise CollectorError(f"@{channel} isn't a public channel (check the name, or it may be private)") from e
        if name == "FloodWaitError":
            raise CollectorError(f"Telegram asks to wait {getattr(e, 'seconds', '?')}s before reading more") from e
        raise CollectorError(f"couldn't read @{channel}: {name}: {e}") from e
    finally:
        if client is not None:
            try:
                runner.call(lambda: client.disconnect(), 10)
            except Exception:  # noqa: BLE001
                pass
        runner.stop()
        ACCOUNT_LOCK.release()


PREVIEW_PAGES = 5          # t.me/s shows ~20 posts per page


class _PreviewParser(HTMLParser):
    """Posts on a public channel's web preview page (https://t.me/s/<name>)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.posts: list[dict[str, Any]] = []
        self._cur: dict[str, Any] | None = None
        self._text_depth = 0          # >0 while inside the post's text <div>
        self._in_date = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "div" and a.get("data-post"):
            self._cur = {"post": a["data-post"], "text": [], "date": None}
            self.posts.append(self._cur)
            self._text_depth = 0
            return
        if self._cur is None:
            return
        if self._text_depth:
            if tag == "div":
                self._text_depth += 1
            elif tag == "br":
                self._cur["text"].append("\n")
            return
        if tag == "div" and "tgme_widget_message_text" in cls and not self._cur["text"]:
            self._text_depth = 1
        elif tag == "a" and "tgme_widget_message_date" in cls:
            self._in_date = True
        elif tag == "time" and self._in_date and a.get("datetime") and not self._cur["date"]:
            self._cur["date"] = a["datetime"]

    def handle_endtag(self, tag: str) -> None:
        if self._text_depth and tag == "div":
            self._text_depth -= 1
        elif tag == "a":
            self._in_date = False

    def handle_data(self, data: str) -> None:
        if self._cur is not None and self._text_depth:
            self._cur["text"].append(data)


def _preview_messages(http: HttpClient | None, channel: str, since: datetime | None,
                      pages: int = PREVIEW_PAGES) -> list[tuple[int, datetime, str]]:
    """Recent posts of a public channel from its web preview, newest first,
    stopping at ``since``. No login needed. Raises CollectorError when the
    channel has no preview (private, or not a channel)."""
    if http is None:
        raise CollectorError("no web access for the channel preview")
    out: list[tuple[int, datetime, str]] = []
    before = None
    for _ in range(pages):
        url = f"https://t.me/s/{channel}" + (f"?before={before}" if before else "")
        status, body = http.get(url, accept="text/html")
        if status != 200:
            raise CollectorError(f"t.me answered {status} for @{channel}")
        p = _PreviewParser()
        p.feed(body.decode("utf-8", "replace"))
        rows = []
        for post in p.posts:
            m = re.fullmatch(r"[^/]+/(\d+)", post["post"])
            if not m or not post["date"]:
                continue
            try:
                date = datetime.fromisoformat(post["date"])
            except ValueError:
                continue
            rows.append((int(m.group(1)), date, "".join(post["text"]).strip()))
        if not rows:
            if before is None:
                raise CollectorError(f"@{channel} has no public web preview (it may be private or not a channel)")
            break
        rows.sort(key=lambda r: r[0], reverse=True)          # the page lists oldest first
        stop = False
        for msg_id, date, text in rows:
            if since and date <= since:
                stop = True
                break
            if text:
                out.append((msg_id, date, text))
        before = rows[-1][0]
        if stop or len(rows) < 5:
            break
    return out


@register("telegram")
class TelegramChannelCollector(Collector):
    type = "telegram"

    def __init__(self, *, name: str, tier: str, config: dict[str, Any], http: HttpClient):
        self.name = name
        self.tier = tier
        self.config = config
        self.http = http
        # Channel username (without @) or numeric id this source represents.
        self.channel = str(config.get("channel", "")).lstrip("@")

    def _item(self, msg_id: int, date: datetime, text: str) -> RawItem:
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        url = f"https://t.me/{self.channel}/{msg_id}" if not self.channel.lstrip("-").isdigit() else None
        return RawItem(source=self.name, external_id=f"{self.channel}/{msg_id}", raw_text=text,
                       url=url, posted_at=date)

    def fetch(self, ctx: FetchContext) -> Iterator[RawItem]:
        if not self.channel:
            raise CollectorError("no channel set for this Telegram source")
        msgs = _account_messages(self.config, self.channel, ctx.since)
        if msgs is not None:
            for msg_id, date, text in msgs:
                yield self._item(msg_id, date, text)
            return
        try:   # public channels: the web preview, no login needed
            msgs = _preview_messages(self.http, self.channel, ctx.since)
        except CollectorError as e:
            if ctx.bot_posts is None:
                raise CollectorError(f"can't read @{self.channel}: {e}; or add your bot to the channel") from e
            msgs = None
        if msgs is not None:
            for msg_id, date, text in msgs:
                yield self._item(msg_id, date, text)
            return
        for p in ctx.bot_posts(self.channel, ctx.since):
            yield self._item(p["message_id"], datetime.fromisoformat(p["posted_at"]), p["text"])
