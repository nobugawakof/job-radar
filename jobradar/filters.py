"""Filtering — keyword then remote.

A posting must pass all configured stages to be sent:

1. Keyword filter — case-insensitive, variant-aware (``fullstack`` also matches
   ``full-stack`` / ``full stack``). At least one keyword must match. An empty
   keyword set disables this stage (send everything).
2. Remote filter — when remote-only is on, a posting passes if it is explicitly
   remote or if its work arrangement is unknown; explicit on-site/hybrid is
   rejected.
3. Region filter — when one or more regions of interest are configured, a
   posting passes if it hires worldwide/anywhere OR its hiring geography
   overlaps those regions, compared as sets of countries ("Germany" fits "EU
   only", "Malaysia" fits "APAC"). A posting that names no place at all is
   handled per ``unknown_location`` (SRS FR-20/21): "review" holds it for you
   to approve, "send" sends it marked "location not stated", "drop" drops it.
   An empty region list disables this stage.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import geo
from .models import Posting


PASS = "pass"
REJECT = "reject"


@dataclass
class Settings:
    keywords: list[str]
    remote_only: bool
    regions: list[str] = field(default_factory=list)
    min_salary_usd_month: int = 0
    chinese_local: bool = False     # posts written in Chinese are taken to be in your regions
    require_salary: bool = False
    exclude_keywords: list[str] = field(default_factory=list)
    # A job that doesn't say where it hires can't be judged by region (FR-20:
    # never silently discarded). Until a review queue exists, it is sent,
    # marked "location not stated", unless this is turned off.
    unknown_location: str = "review"   # review / send / drop


from .salary import annual_usd, monthly_usd  # noqa: E402,F401  (annual_usd kept importable from here)


@dataclass
class FilterResult:
    decision: str            # PASS / REJECT
    matched_keywords: list[str]
    stage: str
    reason: str


def _keyword_pattern(keyword: str) -> re.Pattern[str]:
    kw = keyword.strip().lower()
    parts = re.split(r"[\s\-_]+", kw)
    core = r"[\s\-_]*".join(re.escape(p) for p in parts) if len(parts) > 1 else re.escape(kw)
    return re.compile(r"(?<![a-z0-9])" + core + r"(?![a-z0-9])", re.I)


_PATTERN_CACHE: dict[str, re.Pattern[str]] = {}


def _pattern_for(keyword: str) -> re.Pattern[str]:
    p = _PATTERN_CACHE.get(keyword)
    if p is None:
        p = _keyword_pattern(keyword)
        _PATTERN_CACHE[keyword] = p
    return p


# Known variant expansions so "fullstack" matches "full stack" and vice-versa,
# and so the English keywords also match common Chinese equivalents.
_VARIANTS: dict[str, list[str]] = {
    "fullstack": ["fullstack", "full-stack", "full stack", "全栈"],
    "frontend": ["frontend", "front-end", "front end", "前端"],
    "backend": ["backend", "back-end", "back end", "后端"],
    "web3": ["web3", "web 3"],
    "web2": ["web2", "web 2"],
    "ai": ["ai", "人工智能", "机器学习", "算法"],
    "remote": ["remote", "远程"],
    "devops": ["devops", "运维"],
    "designer": ["designer", "设计师", "设计"],
    "engineer": ["engineer", "工程师"],
    "developer": ["developer", "开发者", "开发工程师", "开发"],
    "programmer": ["programmer", "程序员"],
    "software": ["software", "软件"],
    "web": ["web", "网站", "网页"],
    "mobile": ["mobile", "android", "ios", "移动端", "客户端"],
    "data": ["data", "数据"],
}


def match_keywords(text: str, keywords: list[str]) -> list[str]:
    matched: list[str] = []
    for kw in keywords:
        forms = _VARIANTS.get(kw.strip().lower(), [kw])
        if any(_pattern_for(f).search(text) for f in forms):
            matched.append(kw)
    return matched


def keyword_stage(posting: Posting, settings: Settings) -> tuple[bool, list[str]]:
    haystack = f"{posting.title}\n{posting.description}"
    matched = match_keywords(haystack, settings.keywords)
    return (bool(matched), matched)


def remote_stage(posting: Posting, settings: Settings) -> bool:
    if not settings.remote_only:
        return True
    return posting.is_remote in ("remote", "unknown")


def region_stage(posting: Posting, settings: Settings) -> str:
    """"pass" if no regions are set, the job hires worldwide, or its hiring
    geography overlaps the user's regions; "unknown" if it names no place;
    otherwise "reject"."""
    if not settings.regions or posting.is_worldwide:
        return "pass"
    verdict = geo.region_check(posting.location, posting.description, settings.regions)
    if settings.chinese_local and is_chinese(f"{posting.title}\n{posting.description}"):
        # A Chinese post hires in China / Southeast Asia almost always: keep it
        # unless it clearly names somewhere else, and then let the owner decide.
        return "pass" if verdict in ("match", "unknown") else "unknown"
    if verdict == "unknown" and posting.is_remote in ("onsite", "hybrid"):
        # An on-site job is somewhere specific; if we can't recognise where,
        # it's far more likely outside your regions than in them.
        return "reject"
    return {"match": "pass", "unknown": "unknown"}.get(verdict, "reject")


_HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
_LATIN_WORD = re.compile(r"[A-Za-z]{2,}")


def is_chinese(text: str) -> bool:
    """Is the post written in Chinese (not an English post with a Chinese
    name or two)? Looks at the first 2,000 characters."""
    head = (text or "")[:2000]
    han = len(_HAN.findall(head))
    return han >= 10 and han >= len(_LATIN_WORD.findall(head))


def salary_stage(posting: Posting, settings: Settings) -> bool:
    """Pass unless a salary floor is set and the posting is clearly below it.

    Postings with no parseable salary pass (we can't judge) unless
    ``require_salary`` is on, in which case they're rejected.
    """
    if not settings.min_salary_usd_month and not settings.require_salary:
        return True
    if settings.require_salary and not (posting.salary.raw or posting.salary.max or posting.salary.min):
        return False  # "only jobs that state a salary"
    est = monthly_usd(posting.salary)
    if est is None or not settings.min_salary_usd_month:
        return True  # stated but can't be converted (e.g. period unknown): don't guess
    return est >= settings.min_salary_usd_month


def exclude_stage(posting: Posting, settings: Settings) -> list[str]:
    """Return the excluded keywords that appear in the posting (empty = keep).

    A blocklist for whole categories of role you never want — e.g. marketing,
    sales, growth, design — so a real hiring post in the wrong field is dropped
    even when it happens to match a wanted keyword.
    """
    if not settings.exclude_keywords:
        return []
    haystack = f"{posting.title}\n{posting.description}"
    return match_keywords(haystack, settings.exclude_keywords)


def evaluate(posting: Posting, settings: Settings) -> FilterResult:
    # Blocklist first: an unwanted role category is rejected even if it would
    # otherwise match a wanted keyword.
    excluded = exclude_stage(posting, settings)
    if excluded:
        return FilterResult(REJECT, [], "excluded", f"matched_exclude:{excluded[0]}")

    # An empty keyword set means "send everything" (no keyword gate).
    if settings.keywords:
        ok, matched = keyword_stage(posting, settings)
        if not ok:
            return FilterResult(REJECT, [], "keyword", "no_keyword_match")
    else:
        matched = []

    if not remote_stage(posting, settings):
        return FilterResult(REJECT, matched, "remote", f"remote_only_rejects_{posting.is_remote}")

    region = region_stage(posting, settings)
    if region == "reject":
        return FilterResult(REJECT, matched, "region", "outside_regions_and_not_worldwide")
    if region == "unknown" and settings.unknown_location == "drop":
        return FilterResult(REJECT, matched, "region", "location_not_stated")

    if not salary_stage(posting, settings):
        return FilterResult(REJECT, matched, "salary", "below_min_salary")

    if region == "unknown":
        reason = "review" if settings.unknown_location == "review" else "location_not_stated"
        return FilterResult(PASS, matched, "salary", reason)
    return FilterResult(PASS, matched, "salary", "ok")
