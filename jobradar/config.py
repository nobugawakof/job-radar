"""Configuration.

A single TOML file for everything non-secret; secrets (the Telegram bot token,
Reddit OAuth) come from the environment and never touch the config file. This
is a single-user, Telegram-only build: one keyword set, one remote preference,
one destination chat.
"""

from __future__ import annotations

import logging
import os
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any


# Applications go only to near-perfect matches (owner's request): a lower
# apply_min_score in config.toml is raised to this.
MIN_FIT_SCORE = 90

# The owner's hiring area (owner's request): Greater China = mainland China,
# Hong Kong, Macau and Taiwan; Southeast Asia = the ASEAN countries.
DEFAULT_REGIONS = ("Greater China", "Southeast Asia")


@dataclass(frozen=True)
class Config:
    # Sites to search, as simple URL lists (en = English, cn = Chinese). Both are
    # just source lists; the split is only for your own organisation. Each URL is
    # resolved to the right collector automatically (see jobradar/sites.py).
    en: list[str] = field(default_factory=list)
    cn: list[str] = field(default_factory=list)

    # What to look for.
    keywords: list[str] = field(default_factory=lambda: ["web3", "web2", "backend", "frontend", "ai", "fullstack"])
    # Role categories to always drop, even if they match a keyword (e.g.
    # marketing/sales/growth/design when you only want engineering roles).
    exclude_keywords: list[str] = field(default_factory=list)
    remote_only: bool = True             # always on for the owner (set in code only; config.toml can't turn it off)
    # Salary filter (approximate). min_salary_usd_month drops postings whose
    # parsed pay is below this many US dollars a month (monthly pay as stated;
    # yearly/daily/hourly pay is converted to a month); require_salary drops
    # postings with no stated salary at all. 0 / false = off.
    min_salary_usd_month: int = 0
    require_salary: bool = False
    # Where you can work (countries/cities/blocs, as you'd type them). A posting
    # passes if it's remote-worldwide OR its location overlaps one of these.
    # Not on the dashboard: the owner's area is fixed to Greater China and
    # Southeast Asia (an empty list in config.toml also means that).
    regions: list[str] = field(default_factory=lambda: list(DEFAULT_REGIONS))
    # Posts written in Chinese are taken to hire in that area unless they say
    # otherwise; one that clearly names somewhere else goes to Review.
    chinese_posts_local: bool = True
    # A job must say how to apply (a contact, an email, a link, a messenger ID,
    # or a job-board page); others are dropped before Review, AI and alerts.
    require_contact: bool = True
    # With regions set, jobs that don't say where they hire (SRS FR-20/21):
    # "review" = ask you first (Telegram buttons / dashboard), "send" = send
    # them marked "location not stated", "drop" = drop them.
    unknown_location: str = "review"
    review_expiry_days: int = 14                # unanswered review items expire (FR-25)

    # Where to send.
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None

    # Optional AI extraction (off by default). When on, each posting about to be
    # sent is enriched into cleaner fields + responsibilities/requirements.
    # Provider is "claude" (paid) or "gemini" (Google, has a free tier).
    use_ai: bool = False
    # With AI on, every job about to be sent is also checked against your
    # search (keywords, never-send words, remote, regions, salary floor) and
    # this description, and dropped when it doesn't really match.
    ai_match_description: str = ""
    ai_provider: str = "claude"          # "claude", "gemini" or "openai" (any OpenAI-compatible API: DeepSeek, Qwen…)
    ai_model: str = "claude-opus-5-5"    # Claude: "claude-haiku-5-5" is cheaper; Gemini: "gemini-2.5-flash"
    ai_max_chars: int = 6000             # cap post text sent to the API
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None    # free key from https://aistudio.google.com/apikey
    openai_api_key: str | None = None    # key for the OpenAI-compatible provider (e.g. DeepSeek)
    ai_base_url: str = ""                # its address; empty = https://api.deepseek.com

    # Source credentials — configured here (in the file), no env vars needed.
    # Only fill in the ones for sources you actually use.
    reddit_client_id: str | None = None
    reddit_client_secret: str | None = None
    x_bearer_token: str | None = None    # Twitter/X — requires a PAID X API plan

    # --- Auto-apply (see jobradar/apply/) ---------------------------------
    # "off" (default), "dry_run" (draft each application and show it to you
    # in your bot chat, send nothing), or "auto" (really send).
    apply_mode: str = "off"
    apply_channels: list[str] = field(default_factory=lambda: ["telegram", "email"])  # preference order
    # Stricter gate than `keywords`: a posting must match one of these to be
    # applied to. Required when AI is off (otherwise nothing is applied to).
    apply_keywords: list[str] = field(default_factory=list)
    apply_exclude_keywords: list[str] = field(default_factory=list)
    apply_min_score: int = 90                   # AI fit score (0-100) needed to apply; never below MIN_FIT_SCORE
    apply_daily_cap: int = 10                   # max applications per rolling 24h
    apply_delay_seconds: list[float] = field(default_factory=lambda: [45.0, 120.0])  # random gap between sends
    apply_contact_cooldown_days: int = 30       # never message the same person twice within this
    apply_max_age_days: int = 7                 # don't apply to postings older than this
    applicant_name: str = ""
    resume_source: str = "generated"            # "generated" (from your profile, tailored per job) | "uploaded"
    resume_font_path: str = ""                  # font for the generated PDF; empty = find one on this computer
    resume_page_size: str = "letter"            # "letter" | "a4" | "auto" (Letter for US/Canada jobs, else A4)
    resume_max_pages: int = 3                   # résumés aim for 2-3 pages; warn when longer (0 = no limit)
    resume_pdf_path: str = "resume.pdf"         # your own PDF (resume_source = "uploaded", or as a fallback)
    resume_text_path: str = ""                  # optional plain-text résumé for the AI (else the PDF is sent to it)
    # Language of application messages: "zh" (Chinese, default), "en", or
    # "auto" (the job post's own language). Also used for Job Radar's notices.
    message_language: str = "zh"
    # Used when AI is off or unavailable. Placeholders: {title} {name}.
    apply_template_zh: str = (
        "您好！我在贵司发布的「{title}」职位信息中看到了招聘需求，希望应聘该职位。"
        "附件是我的简历，期待与您进一步沟通，也很乐意随时安排面谈。\n\n谢谢！\n{name}"
    )
    apply_email_subject_zh: str = "应聘：{title}"
    apply_template: str = (
        "Hi! I saw your post for {title} and would like to apply. "
        "My résumé is attached — happy to share more details or jump on a call.\n\nThanks,\n{name}"
    )
    apply_email_subject: str = "Application: {title}"
    # Your own Telegram account (MTProto via Telethon) — a bot cannot DM people.
    telegram_api_id: str | None = None          # from https://my.telegram.org → API development tools
    telegram_api_hash: str | None = None
    telegram_phone: str | None = None           # e.g. "+60123456789" (only used by `telegram-login`)
    telegram_session_path: str = "jobradar-user.session"
    # Job-alert emails read over IMAP (read-only). For Gmail: imap.gmail.com and an App Password.
    imap_host: str | None = None
    imap_port: int = 993
    imap_user: str | None = None
    imap_password: str | None = None
    imap_folder: str = "INBOX"
    imap_days: int = 3                          # how far back to look at the first check

    # Email (SMTP). For Gmail use smtp.gmail.com:587 and an App Password.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_ssl: bool = False                      # true for port 465 (implicit TLS)
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None                # defaults to smtp_user

    # How it runs.
    # Dashboard (`jobradar web`) only: check for jobs automatically every
    # run_interval_hours. Off until you switch it on, so a half-finished setup
    # never sends anything. (`jobradar serve` always runs on schedule.)
    auto_run: bool = False
    state_path: str = "jobradar.db"             # SQLite database (created automatically)
    run_interval_hours: float = 4.0
    catchup_lookback_hours: float = 72.0        # cap how far back a source looks
    first_run_lookback_hours: float = 168.0     # wider window the very first time a source runs
    max_messages_per_run: int = 25              # cap sends per run so a backlog doesn't flood
    max_posting_age_days: int = 15              # drop postings older than this (0 = no limit)
    default_request_interval_seconds: float = 5.0
    message_interval_seconds: float = 3.0       # gap between sends (Telegram flood-limits ~20/min per chat)
    tier_b_failure_threshold: int = 3           # auto-disable a broken scraper
    max_sent_remembered: int = 5000             # bound the state file
    # Remember a similarity signature of each sent posting for this many days,
    # so a reworded repost (next month's HN thread, a cross-post) isn't sent
    # again. 0 = only skip exact re-sends.
    repost_window_days: int = 60
    notify_owner_on_source_disable: bool = True

    @property
    def user_agent(self) -> str:
        from jobradar import __version__

        return f"SocialJobRadar/{__version__} (self-hosted; non-commercial)"


_KNOWN = set(Config.__dataclass_fields__)


# Built-in sources used when the config file lists no [[sources]] of its own.
# These need no extra credentials, so a fresh config with just a Telegram token
# works out of the box. Add [[sources]] to the config to override this list.
DEFAULT_SOURCES: list[dict[str, Any]] = [
    {"name": "bluesky", "type": "bluesky", "tier": "A", "query": "hiring remote developer"},
    {"name": "hackernews", "type": "hn", "tier": "A", "classifier_prior": 1.0},
    {"name": "weworkremotely", "type": "rss", "tier": "A",
     "url": "https://weworkremotely.com/categories/remote-programming-jobs.rss"},
]


def load(path: str | os.PathLike[str] | None = None) -> Config:
    data: dict[str, Any] = {}
    if path is not None:
        p = Path(path)
        if p.exists():
            with p.open("rb") as fh:
                data = tomllib.load(fh)

    kwargs = {k: v for k, v in data.items() if k in _KNOWN}
    # Older configs had a yes/no switch for jobs with no stated location.
    # Jobs that don't say where they hire always wait in Review (owner's rule);
    # a "send"/"drop" saved by the old dropdown or switch is ignored.
    kwargs.pop("unknown_location", None)
    # Older configs had a yearly salary floor; the floor is monthly now.
    if "min_salary_usd_month" not in data and isinstance(data.get("min_salary_usd"), (int, float)) \
            and data["min_salary_usd"] > 0:
        kwargs["min_salary_usd_month"] = int(round(data["min_salary_usd"] / 12))
    if isinstance(kwargs.get("apply_min_score"), (int, float)):
        kwargs["apply_min_score"] = max(int(kwargs["apply_min_score"]), MIN_FIT_SCORE)
    # Only remote jobs are wanted (owner's request): an old `remote_only = false`
    # saved by the dashboard's former switch is ignored.
    kwargs.pop("remote_only", None)
    # The dashboard no longer edits regions; an empty list saved by an older
    # version means "no preference", which is now the fixed default area.
    if "regions" in kwargs and not kwargs["regions"]:
        kwargs.pop("regions")
    cfg = Config(**kwargs)

    # Secrets from the environment win and are never persisted here.
    # Secrets: config-file value is used as-is; an environment variable, if set,
    # overrides it (handy on servers, unnecessary for the desktop .exe).
    overrides = {
        "telegram_bot_token": os.environ.get("JOBRADAR_TELEGRAM_BOT_TOKEN"),
        "telegram_chat_id": os.environ.get("JOBRADAR_TELEGRAM_CHAT_ID"),
        "anthropic_api_key": os.environ.get("JOBRADAR_ANTHROPIC_API_KEY"),
        "gemini_api_key": os.environ.get("JOBRADAR_GEMINI_API_KEY"),
        "reddit_client_id": os.environ.get("JOBRADAR_REDDIT_CLIENT_ID"),
        "reddit_client_secret": os.environ.get("JOBRADAR_REDDIT_CLIENT_SECRET"),
        "x_bearer_token": os.environ.get("JOBRADAR_X_BEARER_TOKEN"),
        "telegram_api_id": os.environ.get("JOBRADAR_TELEGRAM_API_ID"),
        "telegram_api_hash": os.environ.get("JOBRADAR_TELEGRAM_API_HASH"),
        "smtp_password": os.environ.get("JOBRADAR_SMTP_PASSWORD"),
        "imap_password": os.environ.get("JOBRADAR_IMAP_PASSWORD"),
        "openai_api_key": os.environ.get("JOBRADAR_OPENAI_API_KEY"),
    }
    for field_name, env_value in overrides.items():
        value = env_value or data.get(field_name)
        if value:
            cfg = replace(cfg, **{field_name: str(value)})
    return cfg


def source_definitions(path: str | os.PathLike[str] | None) -> list[dict[str, Any]]:
    """Return the [[sources]] from the config file, or the built-in defaults.

    If the config lists no sources of its own, DEFAULT_SOURCES is used so the app
    works with nothing more than a Telegram token configured.
    """
    data: dict[str, Any] = {}
    if path is not None:
        p = Path(path)
        if p.exists():
            with p.open("rb") as fh:
                data = tomllib.load(fh)
    return list(data.get("sources", []))


def build_sources(cfg: Config, path: str | os.PathLike[str] | None) -> list[dict[str, Any]]:
    """Assemble the source list from the config.

    Priority: sites from the `en`/`cn` URL lists, plus any explicit `[[sources]]`
    blocks (for advanced/custom feeds). If none are configured, fall back to the
    built-in defaults so the app still works out of the box.
    """
    from .sites import resolve

    resolved = resolve(list(cfg.en) + list(cfg.cn))
    explicit = []
    for i, block in enumerate(source_definitions(path), 1):
        if not isinstance(block, dict) or not block.get("name") or not block.get("type"):
            logging.getLogger("jobradar.config").warning(
                "ignoring [[sources]] block #%d in the config: it needs both a name and a type", i)
            continue
        explicit.append(block)
    combined = resolved + explicit
    out = combined if combined else [dict(s) for s in DEFAULT_SOURCES]
    # Always-on extras (they don't count as "your sites", so the defaults still apply).
    if cfg.imap_host and cfg.imap_user:
        out.append({"name": "email-alerts", "type": "imap", "tier": "A"})
    if cfg.telegram_bot_token:
        # jobs forwarded to the bot; the sender chose them, so the classifier trusts them
        out.append({"name": "forwarded", "type": "forwarded", "tier": "A", "classifier_prior": 1.0})
    return out
