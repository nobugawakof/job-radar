"""What each account uses at run time.

The administrator ("admin", user 1) only manages: the settings in
config.toml, the Telegram session in ``telegram_session_path`` (reads public
channels) and the bot chat in ``telegram_chat_id``. It doesn't apply for jobs or
sync conversations; any personal data it holds from before accounts can be moved
to a general user (``State.move_personal_data``).

Every other user gets the shared search and the administrator's settings, but:

* their own Telegram account (``sessions/user-<id>.session``), logged in from
  the dashboard with the administrator's Telegram API ID/hash;
* their own bot chat (linked with ``/start CODE``) for alerts and notices;
* their own profile, résumés (``resumes/u<id>/``), applications, queue,
  cooldowns and conversations;
* Telegram only: email goes out from the administrator's mailbox, so it isn't
  used for other people's applications, and no uploaded-résumé fallback.
"""

from __future__ import annotations

import json
import os
import secrets
from dataclasses import replace
from pathlib import Path
from typing import Any

from .config import Config
from .state import ADMIN_ID

LINK_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def is_admin(user: dict[str, Any] | None) -> bool:
    return bool(user) and user.get("role") == "admin" and int(user.get("id", 0)) == ADMIN_ID


def session_path(config: Config, base_dir: Path, user: dict[str, Any]) -> Path:
    if int(user["id"]) == ADMIN_ID:
        p = Path(config.telegram_session_path).expanduser()
        return p if p.is_absolute() else Path(base_dir) / p
    return Path(base_dir) / "sessions" / f"user-{int(user['id'])}.session"


def session_file(path: Path) -> Path:
    return path if str(path).endswith(".session") else Path(str(path) + ".session")


def app_file(base_dir: Path, user: dict[str, Any]) -> Path:
    """Where a user's own Telegram API ID/hash live: next to their login file,
    never in the database (they're secrets, like the session itself)."""
    return Path(base_dir) / "sessions" / f"user-{int(user['id'])}.app.json"


def app_credentials(config: Config, base_dir: Path, user: dict[str, Any]) -> tuple[str, str] | None:
    """(api_id, api_hash) for a user's Telegram login: their own, else the
    server's (config.toml, older setups); None if neither is set."""
    if int(user["id"]) != ADMIN_ID:
        try:
            d = json.loads(app_file(base_dir, user).read_text("utf-8"))
            if d.get("api_id") and d.get("api_hash"):
                return str(d["api_id"]), str(d["api_hash"])
        except (OSError, ValueError):
            pass
    if config.telegram_api_id and config.telegram_api_hash:
        return str(config.telegram_api_id), str(config.telegram_api_hash)
    return None


def save_app_credentials(base_dir: Path, user: dict[str, Any], api_id: str, api_hash: str) -> None:
    path = app_file(base_dir, user)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"api_id": api_id, "api_hash": api_hash}), "utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def has_telegram(config: Config, base_dir: Path, user: dict[str, Any]) -> bool:
    return session_file(session_path(config, base_dir, user)).exists()


def bot_chat(config: Config, user: dict[str, Any]) -> str | None:
    if int(user["id"]) == ADMIN_ID:
        return str(config.telegram_chat_id) if config.telegram_chat_id else None
    return user.get("bot_chat_id") or None


def resume_owner(user: dict[str, Any]) -> str:
    """Sub-folder of resumes/ for this user's files ('' = the administrator's, as before)."""
    return "" if int(user["id"]) == ADMIN_ID else f"u{int(user['id'])}"


def user_config(config: Config, base_dir: Path, user: dict[str, Any]) -> Config:
    """The settings as one user's applications and conversations see them."""
    if int(user["id"]) == ADMIN_ID:
        return config
    creds = app_credentials(config, base_dir, user)
    return replace(config, telegram_session_path=str(session_path(config, base_dir, user)),
                   telegram_api_id=creds[0] if creds else None, telegram_api_hash=creds[1] if creds else None,
                   telegram_chat_id=user.get("bot_chat_id") or None, apply_channels=["telegram"],
                   resume_source="generated", resume_pdf_path="", resume_text_path="", applicant_name="",
                   smtp_host=None, smtp_user=None, smtp_password=None, smtp_from=None)


def new_link_code() -> str:
    return "".join(secrets.choice(LINK_CODE_ALPHABET) for _ in range(8))
