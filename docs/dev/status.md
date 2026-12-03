# Status

Update this file whenever an item is finished or a new one is found. The IDs
come from the audit the owner works through one item at a time; keep them.

## Done (merged or on the working branch)

- Auto-apply (Telegram account + email, dry run/auto, AI or template, résumé PDF).
- Chinese-aware dedup; reworded reposts across runs.
- Web dashboard; SQLite storage.
- B1–B9 bug fixes; B5 bot inbox and public channels via the account.
- S1 review queue.
- `jobradar-data` folder; one-file backup and restore (manual; S8 automatic backups still open).
- Conversations with representatives mirrored from Telegram, Messages tab,
  replies from the dashboard, Chinese/English messages with Chinese the default.
- Résumés generated from a Profile page (required: name, job title, education),
  tailored per job by AI with no-invention checks, as PDF with an embedded
  Chinese font; preview, import from an old résumé, `jobradar resume`.
- Résumé layout copied from the owner's sample; title/verb guards, skill-gap
  report, page limit and paper size, newest-first order (ideas from career-ops).
- Dashboard on other devices: port 80 on every network, addresses printed at launch, Tailscale guide
  (the on-page addresses/QR card was removed at the owner's request).
- Bot tab renamed "Scrape bot settings"; automatic checks moved there from Overview.
- Backup & restore moved from Overview to its own Backup tab (admin only).
- Linux executable built in CI (jobradar-linux) with install.sh + systemd service; README for Ubuntu.
- `sudo jobradar-update`: one-command update from the GitHub release "latest" (published from main).
- X (Twitter): Bearer token field, search and account links as sources, only new posts read.
- Third AI provider: OpenAI-compatible (DeepSeek by default, Qwen etc. by address).
- Ways in for login-walled platforms: forward a job to the bot; job-alert emails (IMAP, read-only);
  Douban groups and Tieba forums (list-page reader).
- Semi-auto mode: the application (message + résumé) goes to the user's bot chat with an "Open chat"
  button; Auto falls back to it for users without a Telegram login.
- New sources: PTT boards (Atom), 电鸭 Eleduck, 程序员客栈 Proginn, 码市 Codemart (list page → posts).
- Auto-apply tab removed; its mode switch is on the AI tab. Applications tab is users-only.
- Telegram on the user side: each user's own API ID/hash on My Telegram; public channels read through the
  t.me/s web preview (no admin login); the admin page has no Telegram card.
- Remote jobs only, always (the switch is gone). Every tab cut to its inputs and results. Auto-apply tab: Mode + Telegram access (2-3 pages, Letter, Chinese fixed). Fit bar 90+, scored on the
  untailored profile before any résumé is made.
- Hiring area fixed to Greater China + Southeast Asia (Chinese posts kept, unclear English posts to
  Review); Regions and the unknown-location choice removed from the dashboard.
- Settings save themselves (no "unsaved changes" bar); the Profile form keeps its Save button.
- Job search "Where to search": paste links (Telegram channels, job pages, feeds), each described with
  its status; replaces the site checkboxes.
- AI final check: with AI on, each job about to be sent must match the search (and the optional
  "Describe the jobs you want"); salary floor in USD per month; 24-hour times in the dashboard.
- Accounts: sign-up/login on `/`, administrator "admin" on its own page `/admin`, Users page (create, restrict,
  delete, new password), per-user profile/Telegram/alerts/auto-apply/messages.
- Admin page is settings and management only; the admin doesn't apply; "Move to this account" hands the
  admin's pre-account data to a general user.

## Open

### Needs real accounts (can't be tested in the cloud sandbox)
| # | Item |
|---|---|
| V1 | Telegram bot: sending jobs, "Find my chat", review buttons, **semi-auto hand-over (URL button + sendDocument PDF)** |
| V2 | Telegram account: login (each user's own API ID/hash), applying, **conversation sync and replies**; **reading public channels through the t.me/s web preview** |
| V3 | Gemini, Claude and **OpenAI-compatible (DeepSeek/Qwen; JSON mode, real answers)** calls, including Chinese drafts, **résumé tailoring and résumé import**, and **the final match check (how strict it is on real posts)** |
| V4 | SMTP email |
| V13 | The CI-built Linux program and install.sh on a real Ubuntu 22.04/24.04 server (systemd, port 80 via AmbientCapabilities, ufw) |
| V12 | X API with a real paid Bearer token (search queries in Chinese, start_time, plan limits) |
| V11 | Forwarding jobs to the real bot; job-alert emails from a real mailbox (Gmail app password, real LinkedIn/JobsDB alert layouts) |
| V5 | Live sites (HN, WeWorkRemotely, Reddit, V2EX, Ruby China, Bluesky; Bluesky search may need a login), **PTT Atom feeds, and the list-page reader on 电鸭 / 程序员客栈 / 码市 / Douban groups / Tieba (never reached from the sandbox; built from sample pages)** |
| V6 | The Windows .exe on real Windows, **including finding Microsoft YaHei/SimHei for the résumé PDF** |
| V10 | Several real users at once: each Telegram login, /start chat linking, alerts fan-out, and auto-apply per user |
| V9 | Opening the dashboard from a real phone on home Wi-Fi and through Tailscale (and the Windows firewall prompt) |
| V8 | Résumé PDFs opened in real viewers (Telegram preview, WeChat, Acrobat, phones); checked here only with poppler |
| V7 | AC-10: a week of real use |

### Not built
| # | Item |
|---|---|
| M1 | Reading email replies (IMAP) into conversations |
| A1 | Per-user email sending (own SMTP) and per-user search keywords/filters |
| A2 | Backups include other users' Telegram logins (only the admin's is in the backup today) |
| R1 | CFF-based fonts (.otf, e.g. Noto Sans CJK) for the résumé PDF |
| R2 | Résumé photo, and more than one layout |
| S2 | Several users |
| S3 | Interactive bot commands (beyond the review buttons) |
| S4 | Browsing, filtering and marking jobs in the dashboard |
| S5 | Storing raw fetched content; keeping rejected posts for 7 days |
| S6 | All job record fields from SRS 5.1 |
| S7 | Delete jobs after 90 days (currently count-based) |
| S8 | Automatic database backups |
| S9 | A full check finishes within 15 minutes (apply pacing can exceed it) |
| S10 | Extraction rules kept in settings |
| S11 | Telegram account setup is still technical (my.telegram.org) |
| S12 | Rank alerts by résumé fit |

### Owner's decision needed
D1–D5 (see decisions.md).

### Docs and tests
| # | Item |
|---|---|
| E1 | `docs/SRS.md` is outdated (Draft 0.1); open questions Q-1 to Q-4 and Q-7 |
| E2 | No direct tests for filters, extraction, regions and site reading |
| E3 | Saving from the dashboard drops comments in `config.toml` (a `.bak` copy is kept) |
