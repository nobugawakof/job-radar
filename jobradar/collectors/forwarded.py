"""Jobs forwarded to the bot (Tier A).

The owner or a user forwards or pastes a job they found anywhere (WeChat,
Xiaohongshu, BOSS直聘…) to the Job Radar bot in a private chat. The bot inbox
stores it, and this source hands it to the next check, where it is filtered,
AI-checked and applied to like any other job.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterator

from ..models import RawItem
from .base import Collector, FetchContext, HttpClient
from .registry import register

CHANNEL = "_forwarded"       # how the inbox files these posts


@register("forwarded")
class ForwardedCollector(Collector):
    type = "forwarded"

    def __init__(self, *, name: str, tier: str, config: dict[str, Any], http: HttpClient):
        self.name = name
        self.tier = tier
        self.config = config
        self.http = http

    def fetch(self, ctx: FetchContext) -> Iterator[RawItem]:
        if ctx.bot_posts is None:
            return
        for p in ctx.bot_posts(CHANNEL, ctx.since):
            yield RawItem(source=self.name, external_id=f"fwd/{p['chat_id']}/{p['message_id']}",
                          raw_text=p["text"], url=None, posted_at=datetime.fromisoformat(p["posted_at"]))
