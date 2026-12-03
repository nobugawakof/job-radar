"""Twitter / X collector.

Uses the official X API v2 recent-search endpoint with a Bearer token. Note the
free read tier was discontinued, so this **requires a paid X API plan** — the
token is billed per request. It's included because the token can be configured
in the file like any other; if you don't have a paid key, just don't add an X
source.

The token comes from ``x_bearer_token`` in config.toml (or the
``JOBRADAR_X_BEARER_TOKEN`` environment variable).
"""

from __future__ import annotations

import html
import json
import os
from datetime import timedelta, timezone
from typing import Any, Iterator
from urllib.parse import quote

from ..models import RawItem
from ..state import parse_iso
from .base import Collector, CollectorError, FetchContext, HttpClient, each_item, parse_json
from .registry import register

_SEARCH_URL = "https://api.twitter.com/2/tweets/search/recent"
MAX_RESULTS = 25          # per search per check: X counts every post read against the plan
# Excluded inside the search itself, so posts outside the owner's area
# (Greater China + Southeast Asia) aren't even read. Query limit: 512 chars.
EXCLUDE = ("-India -Indian -Pakistan -Bangladesh -Nigeria -LPA -INR -Bangalore -Bengaluru -Hyderabad -Pune "
           "-Chennai -Noida -Gurugram -Gurgaon -Mumbai -Delhi -Kolkata -Bhopal -Karachi -Lahore -Islamabad")


@register("twitter")
@register("x")
class TwitterCollector(Collector):
    type = "twitter"

    def __init__(self, *, name: str, tier: str, config: dict[str, Any], http: HttpClient):
        self.name = name
        self.tier = tier
        self.config = config
        self.http = http
        self.query = config.get("query", "(hiring OR \"we're hiring\") (developer OR engineer) -is:retweet")

    def fetch(self, ctx: FetchContext) -> Iterator[RawItem]:
        token = self.config.get("x_bearer_token") or os.environ.get("JOBRADAR_X_BEARER_TOKEN")
        if not token:
            raise CollectorError(
                "X (Twitter) bearer token missing: set x_bearer_token in config.toml "
                "(requires a paid X API plan)"
            )
        query = self.query
        # Only posts with a link or an @mention: one with neither has no way to apply.
        if "has:links" not in query and len(query) + 29 <= 512:
            query = f"{query} (has:links OR has:mentions)"
        if self.config.get("x_exclude", True) and len(query) + len(EXCLUDE) + 1 <= 512:
            query = f"{query} {EXCLUDE}"
        size = max(10, min(100, int(self.config.get("max_results") or MAX_RESULTS)))   # X allows 10-100
        url = (
            f"{_SEARCH_URL}?query={quote(query)}&max_results={size}"
            "&tweet.fields=created_at,author_id"
        )
        # Only what's new since the last check: X counts every post read
        # against the plan's monthly limit. Recent search reaches back 7 days.
        if ctx.since:
            start = max(ctx.since, ctx.now - timedelta(days=6, hours=23))
            url += "&start_time=" + quote(start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        try:
            status, body = self.http.get(url, headers={"Authorization": f"Bearer {token}"})
        except CollectorError as e:
            msg = str(e)
            if "HTTP 401" in msg:
                raise CollectorError("X refused the Bearer token: paste it again (Job search → X)") from e
            if "HTTP 403" in msg:
                raise CollectorError("your X API plan doesn't include search (the free plan can't read posts; "
                                     "a paid plan with search access is needed)") from e
            if "HTTP 402" in msg or "429" in msg:
                raise CollectorError("X says the plan's limit is reached (monthly reads or rate limit); "
                                     "it's tried again at the next check") from e
            raise
        for item in self.parse(body, self.name):
            if ctx.since and item.posted_at and item.posted_at <= ctx.since:
                continue
            yield item

    @staticmethod
    def parse(body: bytes, source_name: str) -> Iterator[RawItem]:
        data = parse_json(body, "X API")
        if "errors" in data and not data.get("data"):
            raise CollectorError(f"X API error: {data['errors']}")
        yield from each_item(data.get("data", []), lambda tweet: TwitterCollector._item(tweet, source_name), source_name)

    @staticmethod
    def _item(tweet: Any, source_name: str) -> RawItem | None:
        text = html.unescape(tweet.get("text") or "").strip()      # X sends "&amp;" etc.
        if not text:
            return None
        tid = str(tweet.get("id"))
        posted = parse_iso(tweet.get("created_at"))
        return RawItem(
            source=source_name,
            external_id=tid,
            raw_text=text,
            url=f"https://twitter.com/i/web/status/{tid}",
            raw_json=json.dumps(tweet),
            posted_at=posted,
        )
