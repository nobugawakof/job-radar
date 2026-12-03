# Decisions log

Newest first. Each entry says what was decided and why, so later work doesn't
undo it by accident.

## Accounts (owner's request, schema v7)
- Owner's choices: open sign-up (log in at once); the administrator can
  create, restrict and delete accounts; users link their own Telegram; users
  get their own auto-apply and their own alerts chat.
- `kof311` is the administrator: created by the migration as user 1 (owner
  of all existing data) with no password. It's reserved at sign-up, so open
  sign-up can't steal it. Its password is set from this computer (Account
  by the first kof311 login, or `jobradar admin-password` on the server).
- Owner runs Job Radar on a machine whose screen they can't see, so the
  first admin password is claimed remotely: while kof311 has no password, a
  login as kof311 with a new password typed twice sets it (owner accepted the
  risk that someone on the network could claim it first; recovery:
  `jobradar admin-password` on the server). The login page and the console
  say when it's unclaimed. Claims are logged with the client address.
- "took too long to respond" from other computers = Windows Firewall on the
  server (its prompt appears on the server's screen); the Overview card shows
  the New-NetFirewallRule command with the real port. No
  `-RemoteAddress LocalSubnet`: on the owner's office network the client was
  likely on another subnet, so that restriction blocked it while IIS/SQL
  Server (rules for any address) worked.
- `web_port` (Dashboard port) is a setting so the double-clicked .exe can use
  another port; a busy port falls back to the next free one and the card says
  so. Port 80 isn't a shortcut: IIS holds it, and Windows' IIS rule only
  covers IIS itself.
- No automatic admin login (owner's request): launching opens the sign-up
  page (`/#signup`), and `?t=` links only redirect to the login page. The
  admin is kof311 with a password like everyone else. The data-folder token
  as a cookie from loopback still counts as the admin, for tests and the
  verify-dashboard script; no browser gets that cookie from the app.
- Per-user rows: user_id on applications, apply_queue, contacts,
  apply_paused, conversations, profile (tables rebuilt; SQLite can't change a
  primary key). Shared: jobs, sent, signatures, sources, runs, review queue.
- Users share the admin's Telegram API ID/hash (one app can log in many
  accounts) and the admin's bot. Alerts chat linking: `/start CODE` handled by
  the bot inbox. Users apply by Telegram only (per-user email is A1) and have
  no uploaded-résumé fallback.
- Every job delivered to the admin is copied to each active user's linked
  chat (best effort). Auto-apply runs per account in sequence
  (`service.EveryoneApplier`), so a run takes longer with more users.
- The admin's Applications page shows everyone's; Messages stay private to
  each account (conversations are personal), even for the admin.
- Passwords: PBKDF2-SHA256, 240k iterations, salted. Session cookie = random
  token; only its SHA-256 is stored. Throttling: 5 failures / 15 min per
  address and per name, then 30 s doubling to 15 min; sign-ups 5 per hour per
  address.

## Administrator "admin" on its own page (owner's request)
- The owner asked for the admin page to be separate, reached with the
  username "admin" and a password the owner chose, and every other name to be
  a general user. Chosen
  reading: username `admin` (replacing kof311; renamed in place, keeping data
  and password) on its own page `/admin`; general users on `/`.
- The password is **not** in the code or repository (owner chose "typed at
  first login"): the first login on `/admin` claims it, as before.
- The login API takes `area` ("admin" / "user"): admin is refused on the user
  page and anyone else on the admin page (same answer whether or not the
  name exists). The server serves the same page for `/` and `/admin`; the
  page picks its side from the path. "kof311" is now an ordinary name.

## The admin page is settings and management only (owner's request)
- The owner said the admin doesn't need the regular users' pages, only the
  settings (bot, AI keys and so on). So the admin has no Profile or Messages
  tab, and the Auto-apply tab keeps only shared settings (mode, which jobs,
  limits, paper size/page limit, templates, the Telegram API ID/hash and the
  channel-reading login). Removed from the page: résumé upload/source,
  applicant name, plain-text résumé, email/SMTP card and test, draft preview,
  and the "send by Telegram/Email" choice (users apply by Telegram only). The
  API endpoints for those still exist (CLI and older setups).
- At run time `EveryoneApplier` and `sync_conversations` skip user 1; the
  admin's bot chat still gets every job alert, and its Telegram session still
  reads public channels.
- Personal data the admin account holds from the single-user days isn't
  deleted: the Users page offers "Move to this account", which creates a
  general user and reassigns every per-user row (`State.move_personal_data`)
  and moves `resumes/*.pdf` paths into `resumes/u<id>/`. The admin's Telegram
  session is not moved (the user links their own again).
- Applications stays on the admin page (everyone's, for oversight).

## Linux build in CI (owner's request)
- `build-exe.yml` has a `linux-binary` job on ubuntu-22.04 (the oldest
  supported glibc, so the binary runs on 22.04+): tests (with fonts-wqy-zenhei),
  PyInstaller with Telethon, a smoke test (start, curl the dashboard), then
  `jobradar-linux-x86_64.tar.gz` (a tarball, because artifact zips drop the
  executable bit) with the binary, example config, README, `install.sh` and
  `jobradar.service` from `packaging/linux/`.
- Port 80: `setcap` on the PyInstaller one-file binary makes it refuse to
  start ("Security validation failure: could not access /proc entry…": file
  capabilities make the process non-dumpable). The service uses systemd
  `AmbientCapabilities=CAP_NET_BIND_SERVICE` instead (tested with capsh as
  `nobody`). setcap is still fine for a source install's Python.
- One-command update: the workflow's `release` job (after both builds, on
  pushes to the default branch or a manual run) replaces the GitHub release
  `latest` (tag deleted and recreated at the commit) with
  `jobradar-linux-x86_64.tar.gz` and `jobradar-windows.zip`. The package has
  a `BUILD` stamp (short sha + date); install.sh copies it to
  `/opt/job-radar/.build` and installs `/usr/local/bin/jobradar-update`, which
  downloads the release (the repo is public: no token), compares stamps and
  runs the new install.sh (port kept). `JOBRADAR_UPDATE_URL` overrides the
  download address (tests).
- `install.sh [PORT]`: the port goes into the unit's ExecStart (`--port`);
  without an argument an update reuses the port of the existing unit, else 80
  (the owner's port 80 was taken on their Ubuntu server).
- Frozen on Linux: no browser is opened without DISPLAY/WAYLAND_DISPLAY
  (`_has_screen`; Python would start a text browser in the console), and the
  "Press Enter to close" pause only happens on a terminal (not under systemd).

## A job must say how to apply (owner's rule)
- Posts with no contact wasted Review and AI calls. `contacts.has_way_to_apply`
  (email, messenger ID, any non-bot @handle that isn't the source channel,
  t.me/name, a link that isn't a link to the post itself, or a source page
  on a non-social host) runs right after classification in `Pipeline.run`;
  misses count as `rejected_no_contact` ("no contact"). `config.require_contact`
  (default true, not on the page) exists for tests. Pending Review items are
  re-checked at each `_queue_for_review` and rejected via "no contact".
- This is looser than `contacts.extract` on purpose: it only asks "can a
  person apply?", while extract decides whom auto-apply messages (strict).
- X queries get `(has:links OR has:mentions)` so contact-less posts aren't
  read at all.

## Indian jobs from X reached the owner (fixed)
- Cause 1: the owner's config.toml kept `unknown_location = "send"` from the
  removed dropdown, so "location not stated" jobs were sent, not reviewed.
  `load()` now ignores `unknown_location` (and `send_unknown_location`): it's
  always "review"; the dashboard can't save it (`FIXED`).
- Cause 2: "Bhopal, Madhya Pradesh 🇮🇳" and "₹5–9 LPA" weren't recognised.
  places.py knows more Indian/Pakistani/Bangladeshi cities and states;
  `places.flags` (regional-indicator pairs) and `places.currency_country`
  (₹/INR/LPA/lakh/crore → IN, PKR, BDT/৳, ₦/NGN) are used by
  `geo.region_check` only when no place name was found.
- X quota: `EXCLUDE` (South Asia terms) is appended to every search when it
  fits X's 512-char query limit (`x_exclude = false` in a [[sources]] block
  turns it off), and `max_results` is 25 instead of 100. Tweet text is
  `html.unescape`d (X sends `&amp;`).

## X (Twitter) set up from the dashboard (owner's choice)
- The X collector (official API v2 recent search, Bearer token) existed but
  was config-only with a fixed English query. Now: `x_bearer_token` field on
  Job search (secret); `sites.py` maps `x.com/search?q=…` to that query and
  `x.com/<account>` to `from:<account>`, adding `-is:retweet`; each link is
  its own source (`x-<slug>` or a sha1 for non-ASCII). `start_time` = the last
  check (at most 6d23h back) keeps reads, and so plan costs, low. 401/403/
  429/402 become plain messages (403 usually means a plan without search).
  Using X's official paid API is within X's terms; nothing is scraped.

## Forwarded links to public pages are read (owner's choice)
- The owner asked whether a browser tool could read WeChat/QQ/Douyin/Weibo.
  Answer: only public pages; feeds and groups need a login or the app, and
  logged-in automation is declined (terms, account bans, legal risk in
  China). Chosen instead: a forwarded message that is mostly a link
  (<30 chars of other text) is opened once by `listing.read_link` in the bot
  inbox handler, so the reply says right away whether it worked.
- `read_link`: https only; `LOGIN_ONLY` domains (Weibo, Douyin, XHS, Zhihu,
  qq.com except `mp.weixin.qq.com`, BOSS…) refused without fetching; bot-check
  pages refused (`is_challenge`, now including 环境异常 / 完成验证后); needs
  ≥50 chars of text. robots.txt is not consulted for this one fetch: it's a
  page the person chose, like opening it in a browser or a link preview; the
  crawling sources still follow robots.txt. Stored text = title, page text,
  URL (so contacts and the link survive), then the normal forwarded source.

## Third AI provider: OpenAI-compatible (owner's choice: "both")
- The owner's AWS Hong Kong server is refused by Claude (and Gemini isn't
  offered there). Chosen: move the server to a supported region later, and
  add `ai_provider = "openai"` now: any chat-completions API in JSON mode
  (`ai._openai_json`), `ai_base_url` (empty = https://api.deepseek.com, https
  only) and `openai_api_key` (secret). It reuses the Gemini field lists
  (`_GEMINI_FIELDS`, `_DRAFT_GEMINI_FIELDS`, …) for the shape, since there's
  no shared JSON-schema dialect. PDFs aren't supported (`_parts_text` raises);
  the profile is text anyway. A Claude/Gemini model name is replaced by
  `deepseek-chat`, and the page clears a model name from another provider
  when switching. `ai.key_for(config)` is the one place that picks the key.
- The résumé no-invention checks (`resume/content.py`) apply to every
  provider's output unchanged.

## Bot-check pages and unavailable AI (found on the owner's server)
- 电鸭 answered a post URL with its CAPTCHA page ("验证码加载中… 点击验证"),
  which the listing reader sent on as a job. `listing.is_challenge` (bot-check
  words in short pages) now skips such a post page; a challenged list page or
  all-challenged posts raise a CollectorError (Tier B auto-disable). Never try
  to pass a challenge.
- The owner's server is AWS Hong Kong: Claude answers 403 "Request not
  allowed" (unsupported region). `ai.enrich` keeps a one-line `last_error`;
  the pipeline sends one alert per check with `ai.explain()`. Don't suggest a
  VPN/proxy to get around a provider's region limits.
- 程序员客栈 fails TLS verification (incomplete certificate chain) and 码市
  refused connections from that server: left to auto-disable; never turn off
  certificate checks.

## Login-walled platforms: forward, job-alert emails, Douban/Tieba (owner's choice)
- The owner asked for code that bypasses the anti-scraping of WeChat,
  Xiaohongshu, BOSS直聘 etc. Declined: logging in with automation, copying
  request signatures or solving CAPTCHAs breaks their terms and can be a crime
  in China (非法获取计算机信息系统数据罪). Offered instead, all chosen:
- **Forward to the bot**: `BotInbox.on_private` gets every private non-command
  message; `Service._forwarded` accepts it only from the admin's chat or a
  user's `bot_chat_id`, refuses bare links (<30 chars of non-URL text), stores
  it as a bot post on channel `_forwarded`; the always-on `forwarded` source
  (`collectors/forwarded.py`, `classifier_prior` 1.0) reads it at the next
  check. Added in `build_sources` after the defaults decision, so the built-in
  sites still apply when no site is listed.
- **Job-alert emails**: `collectors/imap.py` (stdlib imaplib/email):
  select read-only, SEARCH SINCE, FETCH BODY.PEEK[] (never marks read), last
  50 emails within `imap_days`. `split_jobs`: one item per job-like link with
  the up-to-4 lines before it; unsubscribe/settings links ignored; no job
  links → the whole email. HTML parts are turned into "text <url>". Source
  `email-alerts` exists once `imap_host` and `imap_user` are set; password is
  a secret (SECRET_KEYS, env `JOBRADAR_IMAP_PASSWORD`). Card on Job search.
- **Douban groups / Tieba**: listing collector with `link_pattern`
  (`/group/topic/<n>` from `/group/<id>/discussion`; `/p/<n>` from
  `f?kw=`). Tieba puts its thread list in an HTML comment, so `_Links` parses
  links inside comments. douban.com left UNSUPPORTED except group links.
  Tieba source names use a sha1 of a Chinese forum name (Python's `hash()` is
  randomised per process and once made names change on every restart).

## Semi-auto mode (owner's request)
- my.telegram.org kept refusing to create apps ("Too many attempts"), so users
  may never get an API ID. `apply_mode = "semi"`: the Applier runs as usual
  (fit ≥ 90, tailored résumé, draft) but `_deliver` calls `_hand_over` instead
  of a sender: an HTML message (job, numbered steps, the draft in `<code>`
  for tap-to-copy, an inline "Open chat with @x" URL button to t.me/x) and the
  PDF via `TelegramTransport.send_document` (stdlib multipart), through
  `Service.hand_over` to the user's bot chat. Status `handed_over` (counts
  toward the daily cap, `_DONE`), contact cooldown marked.
- `EveryoneApplier`: mode per user. Auto + no Telegram login → semi; semi
  needs a bot chat (else skipped); dry run needs a login or a bot chat. Semi
  users get `apply_channels = ["telegram", "email"]`, since the user can send
  either (email: address + subject in the text, no button: Telegram buttons
  can't be mailto).
- Phrases in `apply/language.py` (zh/en): handover, handover_tg,
  handover_email, open_chat, handover_file.

## Chinese-community sources: PTT, 电鸭, 程序员客栈, 码市 (owner's choice)
- The owner asked which Chinese platforms can be read. Only public,
  login-free, server-rendered pages qualify; WeChat, Xiaohongshu, Douyin,
  Weibo, Zhihu, BOSS直聘, 猎聘, 拉勾, 脉脉, QQ, LINE, Dcard, LIHKG can't (login,
  signed requests, anti-bot). The owner picked 电鸭, PTT Soft_Job and
  程序员客栈 / 码市.
- PTT: `sites.py` maps `ptt.cc/bbs/<board>` to `https://www.ptt.cc/atom/<board>.xml`
  (existing RSS/Atom collector, Tier A).
- The other three have no feed: new `listing` collector (Tier B). List page →
  same-host links matching `link_pattern` (default: /posts|p|o|projects|
  outsource|jobs|topics|threads|articles/<id>) → up to `max_posts` (10) post
  pages → title (h1 or <title> minus " - Site") and text (article/main if it
  has >80 chars, else the body minus nav/header/footer/script). robots.txt is
  read once per check. No links → "may be built by JavaScript" error, so a
  SPA (codemart may be one) auto-disables after 3 checks with an alert.
- None of these sites was reachable from the sandbox: the parsers are tested
  on hand-made sample pages only (status V5). The real list-page URLs and
  post paths are best guesses; a pasted category URL is used as given.

## No Applications tab on the admin page (owner's request)
- The admin doesn't apply, so its Queue was always empty and the all-users
  list wasn't wanted. The tab is user-only (`data-user-only`); the admin
  Overview's Applications tile counts everyone's (`State.application_counts_all`),
  and the Users page keeps each user's "Sent". `/api/applications` still
  returns all users' rows for the admin (unused by the page).

## No Auto-apply tab: its Off / Dry run / Auto switch is on the AI tab (owner's request)
- After the Telegram card left, the tab held only the mode, and auto-apply
  needs AI anyway, so the "Auto-apply" card sits under the AI settings. The
  AI nav item carries the on / dry run badge (`#nav-apply`). A stale
  `jr-tab = "apply"` in sessionStorage falls back to the first visible tab.

## Telegram is a user thing, not the admin's (owner's request)
- The admin page's "Telegram access" card (API ID/hash + the admin's own
  login, used only to read channels) is gone, and so is the backup's "include
  the Telegram login" box.
- Public channels: `collectors/telegram.py` reads `https://t.me/s/<name>`
  (stdlib `HTMLParser`, up to `PREVIEW_PAGES` pages via `?before=`), after an
  old server login if one still exists and before the bot inbox. No preview
  (private / turned off) → bot posts, else a clear error. Source rows no
  longer warn about a login.
- API ID/hash: the owner chose "each user enters their own" over one server
  value. Stored per user in `sessions/user-<id>.app.json` (0600, next to the
  session file; secrets stay out of the DB). `accounts.app_credentials` falls
  back to config.toml's values for older setups; `user_config` injects them.
  `POST /api/tg/app` (user role; the admin is refused) validates a numeric ID
  and a 32-hex hash. The My Telegram form keeps the two fields visible until
  linked ("Saved" placeholder; blank keeps the saved values) so a wrong hash
  can be fixed. Deleting a user logs out with their own credentials and
  removes the file.

## Fit bar 90, judged before tailoring (owner's request)
- The owner worried the AI would tailor the résumé until it scored 80+, so
  every recommended job would be applied to. It doesn't: `Applier.run` calls
  the drafter first (`ai.draft_application` with `profile.facts_text`, the
  profile as entered) and only builds the tailored résumé
  (`_resume_for`) after the score passes. The tailored résumé is never
  scored. `tests/test_fit_bar.py` pins this.
- Bar raised to 90 (`MIN_FIT_SCORE`): the default, and `load()` raises any
  lower `apply_min_score` to 90; the dashboard can't save it (`FIXED`). The
  rubric in `_DRAFT_SYSTEM` now says the résumé is untailored, gives bands
  (<50 / 50-89 / 90+ only when every main requirement is shown) and that most
  postings score below 90.

## Auto-apply tab: Mode + Telegram access only (owner's request)
- The Résumés card (paper size, page limit) and the Applications card
  (message language, fit score slider, apply-only / never-apply words) are
  gone. Defaults: Letter, Chinese, `apply_min_score` 80 (was 70: "the fit
  score should be high; that's the point of the AI"), `resume_max_pages` 3
  (was 2: owner wants about 2-3 pages). The tailoring prompt now asks for
  about 2-3 pages, dropping the least relevant bullets rather than inventing
  or merging (content.py keeps any cited subset). Values already in
  config.toml still apply.
- Without AI the dashboard can't set `apply_keywords`, so auto-apply needs AI;
  the mode note says "Needs AI" when a mode is on and AI is off.

## Every tab: only what's needed (owner's request: "as simple as possible")
- Owner chose "all tabs". No subtitles, hints, notices or explanatory
  paragraphs; security notes shrink to one line (My Telegram). Overview: tiles,
  a one-line last check (fetched → matched → sent · to review, plus alerts)
  and recent jobs; the Get-started checklist (and `checklist` in /api/state),
  check history and per-source table are gone. Scrape bot settings: one Bot
  card (token, find chat, test) and a Schedule card. Auto-apply: Mode,
  Résumés, Applications, Telegram access; Safety limits and the templates
  left the page (config.toml only, README lists them). Backup: the two
  buttons and the login checkbox.
- When adding UI, keep to this: a label and the control, no hint line, unless
  the owner asks.

## Job search tab: only what's needed (owner's request: "as simple as possible")
- Two cards. **Sources**: link box + rows (kind, status, link, Remove; the
  explanation only for a link that can't be read, plus the Telegram-login
  warning). **Filters**: Keywords, Exclude, Job description (AI check), Min
  salary (USD / month), Max job age (days). No subtitle, hints or notices.
- Removed from the page (still in config.toml with their values):
  `require_salary`, `repost_window_days`, `max_messages_per_run`. Removed
  entirely: the Popular suggestions (`SUGGESTED_SITES`), the empty-list note,
  the built-in/[[sources]] status list, the AI-off hint, the rules notice.
  The fixed rules (remote only, Greater China + SEA, Review) are in the README.

## Remote only, always (owner's request)
- The owner only looks for remote work, so the "Remote jobs only" switch is
  gone and `load()` ignores `remote_only` in config.toml (an old `false` saved
  by the switch would otherwise stick). `Config(remote_only=False)` in code
  still works; tests use it to test other stages.

## Fixed hiring area: Greater China + Southeast Asia (owner's request)
- The owner removed Regions and "Jobs that don't say where they hire" from the
  dashboard and gave a rule: Chinese posts are local (China / SEA); English
  posts only when they name China, SEA or worldwide; unclear → Review, where
  the owner decides before anything is sent.
- Implemented as defaults, not a new code path: `Config.regions` defaults to
  `DEFAULT_REGIONS` ("Greater China", "Southeast Asia"), `unknown_location`
  stays "review", and `chinese_posts_local = True` makes `region_stage` pass
  Chinese posts that name no place or a place in the area, and send ones that
  name somewhere else to Review ("unknown"). `filters.is_chinese`: at least 10
  Han characters and at least as many as Latin words in the first 2,000
  characters, so an English post naming 字节跳动 stays English.
- An empty `regions = []` in config.toml (saved by older dashboards) loads as
  the default area. A `Config()` built in code with `regions=[]` still means
  "no region filter": older pipeline tests pin that, since they test other
  things with English posts that name no place.
- Review messages (bot and tab) now say the job needs a check because it's
  unclear whether it hires in the area.

## Settings save themselves (owner's request)
- No "unsaved changes" bar. `setDirty(k, v, delay)` queues a key and
  `flushSettings()` posts the queued keys to `/api/config` (one save at a
  time; edits made meanwhile go in the next one). Clicks, switches, selects,
  chips and the source list: delay 0. Typed text: 900 ms after the last
  keystroke, and at once on `change` (leaving the field). Secret fields
  (`data-secret`) only save on `change`, so a half-pasted key is never stored.
- A refused value stays in `dirty` (shown, not retried) with a "Not saved"
  note and a toast; the next edit retries. After a save, `render()` (not
  forced) so the field being typed in isn't overwritten.
- The Profile form keeps its Save button: `resume.profile.validate` refuses an
  incomplete profile, so autosave would fail while it's being filled in.

## "Where to search": one list of links (owner's request)
- The two checkbox grids (Global / Chinese) plus a hidden "Other sites" box
  were hard to read. Now one list: paste links (one per line), each row shows
  `sites.describe()` (kind, detail, `needs` = telegram_login), its status
  aggregated over the sources it resolves to (`names`), and Remove. Unreadable
  links are refused on Add with the reason; links fully covered by an
  existing row (v2ex.com already covers go/jobs) are reported as duplicates.
- Storage stays `en` (no new key): the dashboard saves the whole list there
  and clears `cn`; `build_sources` still reads both. `describe` and
  `resolve` share `_resolve_text`, so the row always matches what a check
  reads. `describe` never logs (it runs on every state request).
- Popular sites are one-click buttons (`SUGGESTED_SITES` in web/app.py), hidden
  once their sources are in the list. "Source status" now only lists sources
  that don't come from the list (built-in defaults or `[[sources]]` blocks).

## AI final check, monthly salary, 24-hour times (owner's request)
- The owner saw many irrelevant jobs. The keyword stage only asks "is a
  keyword mentioned", so "AI" in a sales post's company blurb passed. The AI
  enrichment call (already made once per job about to be sent) now also
  returns `matches_search` + `mismatch_reason`, judged against the search
  built by `Pipeline._search_criteria()` (keywords, exclude words, remote,
  regions, monthly floor, `ai_match_description`). No extra API call. Only an
  explicit `false` drops a job; AI failure keeps it (rules decide). The post
  is marked untrusted in the prompt. Dropped jobs are logged with the reason
  and counted with the AI vetoes (`rejected.by AI` in the run summary).
- It still runs only on jobs about to be sent (after the per-check cap), so a
  check can send fewer than the cap; the rest go next time.
- Salary floor is monthly (`min_salary_usd_month`), compared with
  `salary.monthly_usd`: monthly pay as stated (14薪 not spread, as a Chinese
  job seeker reads 月薪), other periods via a year / 12. The old yearly
  `min_salary_usd` is converted on load (÷ 12) and removed from config.toml
  the next time the floor is saved.
- The dashboard always shows times in 24-hour form (`hourCycle: "h23"`),
  whatever the browser's locale. Bot messages contain no clock times.

## Port 80, open to every network (owner's request)
- The owner's server is an AWS Windows VM reached over the internet; the
  private 10.x address, an unopened security-group port and Windows Firewall
  made 8765 a headache. Owner asked: port 80 by default, no port setting, and
  reachable from external networks.
- So: listen on 0.0.0.0:80 always (`--host 127.0.0.1` keeps it local; a
  hidden `--port` exists for tests). No `web_port` / `web_allow_network`
  settings any more (old configs' keys are ignored).
- Port 80 busy (IIS) → 8080-8089, with a clear message on the card and in the
  window; Job Radar never stops IIS.
- On Windows, when run as administrator, Job Radar adds/updates the inbound
  rule "Job Radar dashboard" for its port via netsh (`web/firewall.py`);
  otherwise it shows the PowerShell command.
- Security trade-off accepted: plain HTTP over the internet, open sign-up,
  first kof311 login claims the admin password. The README says to claim it
  first.

## Dashboard on other devices (owner's request, superseded above)
- Off by default; `web_allow_network` (Overview switch) binds 0.0.0.0 on the
  next start. `--host` on the command line wins over the switch.
- Login stays the secret link → HttpOnly cookie; no Host check when listening
  on the network (the cookie/token is what protects it; a DNS-rebinding page
  never has the cookie). Plain HTTP on the LAN is accepted for a trusted home
  network; the README recommends Tailscale for anything else and warns
  against port forwarding. No HTTPS: a self-signed certificate would need the
  owner to accept warnings on every device, and Tailscale already encrypts.
- Addresses come from `web/netinfo.py`; 100.64.0.0/10 is labelled Tailscale.
- The Overview's "Use on other devices" card (addresses, QR codes, firewall
  notes) was removed at the owner's request: a running service should simply
  be reachable on its network, so the page doesn't need to explain it. The
  QR encoder (`web/qr.py`) went with it; `/api/state` has no `network` key.
  The console still prints the addresses, the firewall result and the
  port-80-taken warning, and the firewall rule is still added at launch.
- The automatic-check switch and interval live on the bot tab (renamed
  "Scrape bot settings", internal id still `telegram`) as Step 4, not on
  Overview (owner's request).

## Ideas taken from career-ops (owner's request)
- The owner pointed at career-ops (MIT). It uses the same overall design as
  ours: one source of facts, the AI returns JSON, deterministic rendering, and
  checks before anything is sent. The owner chose to adopt four of its ideas,
  all written independently in Python:
  1. **Title check and verb drift.** Titles stay exactly as written (only
     translated, without seniority words); bullets and the summary may not
     gain scope verbs. career-ops warns a person; Job Radar runs unattended,
     so a failing rewrite falls back to the owner's text.
  2. **Skill gaps.** existing / supported / gap without AI
     (`resume/skillgap.py`, a fixed vocabulary in English and Chinese). Shown
     in notices and the Preview, and passed to the AI as "never claim".
  3. **Page budget and paper size.** Default 2 pages, warning only (sending
     isn't blocked, since nobody is there to trim). Paper: Letter (the
     sample) / A4 / auto by the job's country via `places.find`.
  4. **Reverse-chronological order.** Experience sorted by start date; left
     alone when a date can't be read.
- Not adopted: Playwright HTML→PDF (needs a browser install), the competency
  tag grid (not in the owner's sample), interactive warnings.

## Résumé layout follows the owner's sample
- The owner supplied a sample résumé (.docx) to copy. Measured from it: US
  Letter; margins 36 pt top/bottom, 45 pt sides; name 20 pt bold #1A1A1A;
  title line 11 pt bold #1F3A5F ("title · speciality"); headings 12 pt bold
  #1F3A5F with a 1 pt rule; body 10 pt; "Role — Company" 11 pt bold (company in
  navy) with grey dates on the right; italic grey team/area line; navy "•"
  bullets; "◆ project" 10.5 pt bold with a grey "技术栈：" line; education
  "major · degree · school" on one line with grey notes; languages joined with
  " ｜ ". Headings: 职业概述, 技术技能, 工作经历, 重点项目, 教育背景, 语言能力.
- New optional fields for it: `focus` (speciality), experience `area`,
  project `stack`. Skills lines are kept verbatim (labels before "：").
- The sample uses Noto Sans CJK SC, a CFF font we can't embed (R1); Microsoft
  YaHei (with msyhbd for bold) is the closest on Windows. Real bold is used when
  a bold sibling font exists, otherwise bold is drawn by stroking.
- The sample's content stays out of the repository (personal data); only
  made-up profiles are used in tests and checks.

## Generated résumés (schema v6)
- The owner asked for résumés made automatically from a simple profile instead
  of uploading one. Required: name, job title, education; everything else is
  optional. Section order (owner's spec): name, job title, introduction, tech
  stack, work experience, projects, education, languages.
- **Owner's choices:** experience, projects, skills and languages come from
  optional profile fields (the AI may not invent them); a résumé tailored to
  each job; sent as PDF.
- No-invention guard: the AI cites a verbatim `source` for every skill and
  bullet; the source must be in the profile (in that entry's details, for
  bullets), and the numbers must be in the source. Failures fall back to the
  owner's text. Entries are referenced by index, so dates and organisations
  can't drift. The intro can't contain numbers that aren't in the profile.
- One AI call per application for the résumé, made only after the fit score
  passes; dry runs make the résumé too, so the owner can check it.
- The PDF is written with the standard library: a full TTF subsetter and PDF
  writer instead of a dependency. Fonts come from the OS; a missing Chinese
  font is a clear error, and the uploaded PDF is the fallback.
- The profile is stored in the database (personal data, not secrets) so it's
  backed up; generated PDFs aren't backed up.
- `resume_source = "generated"` is the default. With an incomplete profile, an
  uploaded PDF is still used, so existing setups keep working.
- The profile name signs messages (`applicant_name` is the fallback).

## Conversations and language (schema v5)
- **The real conversation lives in the owner's Telegram account. Job Radar mirrors it.**
  - Applications are sent from that account, so the owner can also continue
    from their phone.
  - The sync reads only chats with contacts Job Radar applied to (the
    `conversations` rows), using `min_id` from the last stored message id.
  - Messages the owner sends from the phone are stored as `out`.
- One conversation per representative, `(channel, contact)`, even across jobs.
  Each message records which job it was about.
- Sync runs after every check (lock timeout 60 s), every 300 s in the dashboard,
  and on "Check for replies". New incoming messages are unread and trigger a 💬
  bot notice.
- **Email replies are not read** (that would need IMAP). Sent mail and
  dashboard replies are recorded, and replies use `Re: <original subject>`.
- Dry runs store the draft in `applications.message` but create no conversation.
- `message_language`: `zh` (default, the owner's request), `en`, or `auto`
  (CJK ratio of the post).
  - With `zh`, the AI writes Simplified Chinese even for English posts and
    keeps technical terms as they are.
  - Templates: `apply_template_zh` / `apply_email_subject_zh` and the English
    `apply_template` / `apply_email_subject`.
  - English-path tests must set `message_language="en"`.

## Data folder and backup
- Everything lives in `jobradar-data/`, and old loose files are migrated
  automatically.
- `config.toml` and the Telegram session stay as separate files on purpose.
  Secrets are kept out of the shareable database, and the session file belongs
  to Telethon.
- Backup is one zip. Restore moves replaced files aside and never deletes them.
- Checking whether a corrupt database is in use opens it read-only through a
  URI, so the check can't change the file.

## Telegram channels and bot inbox (B5)
- A single bot inbox reads `getUpdates`, confirms them and persists the offset.
  The old code re-read the same 100 updates forever.
- Public channels are read through the owner's account (no need to join).
  Without an account, the bot's channels are used.

## Review queue (S1)
- When regions are set, jobs that don't state a location go to a review queue
  instead of being dropped or sent (spec FR-20).
  - The owner reviews them with ✅/❌ in Telegram or the dashboard.
  - Unanswered jobs expire after 14 days.
  - Setting `unknown_location = "send"` restores the old behaviour.

## Filtering fixes
- **B4:** regions compare sets of countries, so groupings like EU, EMEA and APAC
  work. Jobs with no stated location aren't silently dropped. A "City, ST"
  pattern catches US on-site jobs; on-site with an unknown place is rejected;
  ambiguous US state codes are excluded.
- **B3:** salaries are parsed in any currency and Chinese formats (月薪 20-30K,
  2万, 16薪), and numbers that aren't pay are skipped. Whether ¥ means CNY or
  JPY depends on the place.
- **B2:** "global", "international" or "anywhere" in a company blurb doesn't make
  a job worldwide.
- **B1:** each source fails on its own. An XHTML error page is not an empty
  feed: the parser checks the root tag.

## Small fixes (B6–B9)
- **B6:** contacts are masked in logs.
- **B7:** the age limit defaults to 15 days, matching the docs.
- **B8:** one check at a time across processes, with a stale lock taken over.
- **B9:** run history is persisted.

## Dedup
- Chinese text uses character shingles. Reworded reposts are caught across runs
  with MinHash/LSH plus a role guard, so different roles at one company aren't
  merged.

## Storage
- SQLite (stdlib) replaced the JSON state file. The old JSON is imported once
  and renamed `.migrated`.

## Auto-apply (owner's choices)
- The owner chose: dry run first, then auto; AI-tailored messages with a
  template fallback; attach the PDF; Telegram first, then email.
- Safety rails:
  - each posting once;
  - a 30-day cooldown per contact;
  - a daily cap of 10 per 24 h;
  - a random 45–120 s gap between sends;
  - back off on PEER_FLOOD / FLOOD_WAIT.

## Deliberate spec differences (D1–D5, awaiting the owner's decision)
- **D1:** one message per job, not a digest.
- **D2:** a single 403 is temporary.
- **D3:** Reddit via RSS.
- **D4:** Claude is optional and paid.
- **D5:** auto-apply and AI aren't in the spec.
