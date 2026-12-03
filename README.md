# Social Job Radar — Telegram edition

A tiny self-hosted bot that scrapes job postings from social platforms, keeps
the ones matching your keywords and remote preference, and pushes them to you
on **Telegram**. It can also apply for you, and you set it up from a local web
dashboard. No paid services and nothing to install: pure Python 3.11 standard
library, with a single-file **SQLite** database (`jobradar.db`).

> An earlier, larger implementation (with a review queue) is preserved in git
> history (branch `claude/requirement-implementation-22epkg`, commit `43c81ee`).

## How it works

```
 sources ──▶ collect new items ──▶ classify (is this a job?) ──▶ extract fields
 (Tier A/B)   since last run          recall-first                (title/remote/salary)
                                                                        │
                                                                        ▼
                          send one message          drop already-sent   keep those matching
   Telegram  ◀───────────   per posting     ◀──────  (jobradar.db) ◀───  keyword/remote/region/salary
                                                          ▲
                                                   merge duplicates
                                                   across sources
```

Everything Job Radar remembers lives in one **SQLite** database file,
`jobradar.db`, in the `jobradar-data` folder. SQLite is built into Python, so there's no
database server to install or run. The file holds:

| Table | What it remembers |
|---|---|
| `sent` | Fingerprints of every job already sent, so nothing is sent twice |
| `jobs` | Each delivered job: title, link, source, salary, location and the full original text |
| `signatures` | Similarity signatures of sent jobs, to recognise reworded reposts |
| `sources` | Each source's last successful check, failure count, and whether it's switched off |
| `applications`, `apply_queue`, `contacts`, `apply_paused` | Auto-apply history, waiting jobs, who was contacted, and paused channels (per account) |
| `conversations`, `messages`, `profile` | Each account's conversations with recruiters and résumé profile |
| `users`, `sessions` | Accounts (passwords stored hashed) and logged-in browsers |
| `meta` | The last run time, plus the schema version in SQLite's `user_version` |

Every change is committed as it happens, in a transaction, with SQLite's
write-ahead log (WAL). A crash or a closed laptop can't leave the file
half-written, and the dashboard and a command-line run can use it at the same
time. Old tables are kept to size automatically (`max_sent_remembered`, default
5,000 per table, and `repost_window_days` for signatures). You can open the file
with any SQLite tool, for example `sqlite3 jobradar.db "select sent_at, title from jobs order by sent_at desc limit 10"`.

**Upgrading from an older version:** the first time it starts, Job Radar imports
the old `jobradar-state.json` into `jobradar.db` and renames the JSON to
`jobradar-state.json.migrated`. Nothing is re-sent.

**Delivery is safe against outages.** A posting is only recorded as "sent" after
the Telegram message actually goes out, and a source's watermark only advances
once its postings are delivered. If Telegram is down (or you haven't configured
a token yet), nothing is marked sent — the postings are simply re-detected and
sent on the next run.

## Quick start — the dashboard (recommended)

Everything is set up from a page in your browser: no config file to edit.

- **Windows:** download `jobradar-windows` from the repo's **Actions** tab
  (the *build-exe* workflow), unzip it, and double-click `jobradar.exe`.
- **Python 3.11+** (any OS):
  ```bash
  python3 -m jobradar.cli web
  ```

Your browser opens the dashboard. Set it up in three steps:

1. **Scrape bot settings.** Create a bot with @BotFather, paste its token, press
   **Start** in your bot, then click **Find my chat**. No need to look up your
   chat id by hand.
2. **Job search.** Under **Sources**, paste the places to search (a
   Telegram channel, a job board page, an RSS feed), and type your keywords.
3. **Switch on automatic checks** at the bottom of **Scrape bot settings**
   (and choose how often: every 1–24 hours).

Optional: the **AI** tab (paste a free Gemini key, then click **Test**), which
also holds the **Auto-apply** switch (Off / Dry run / Semi-auto / Auto; it
needs AI).
**Activity** shows what happened and why; each user sees their own
applications on their **Applications** tab.

The dashboard shows only the settings you need. Less common ones are set in
`config.toml` and keep their values: applications per day (`apply_daily_cap`),
wait between sends (`apply_delay_seconds`), contact cooldown
(`apply_contact_cooldown_days`), maximum job age for applying
(`apply_max_age_days`), the fit score needed (`apply_min_score`, 90 at least), the
message language (`message_language`, Chinese), apply-only / never-apply words
(`apply_keywords` / `apply_exclude_keywords`), paper size (`resume_page_size`),
the page limit (`resume_max_pages`, 3), the message templates used without AI
(`apply_template_zh` / `apply_template`), the repost window
(`repost_window_days`), most jobs per check (`max_messages_per_run`) and
"only jobs that state a salary" (`require_salary`).

Settings save themselves: a click, switch, dropdown or list change is saved at
once, and typed text as soon as you pause or leave the field (a small "Saved"
note shows it). API keys and tokens are saved when you leave their field. The
Profile page is the exception: it has a **Save profile** button, because a
profile can only be saved once name, job title and education are filled in.

Keep the window open: closing it stops Job Radar. The dashboard is on port 80
and other computers can open it too (see below); everyone logs in with an
account; launching Job Radar opens the **Create account** page. Secrets are
never shown back in full.

### Open the dashboard from other computers and the internet

Job Radar listens on **port 80 on every network**, so other computers open it
at `http://<server address>/` and log in (see **Accounts** below). There's
nothing to switch on. The window prints the addresses when Job Radar starts;
any device on the same network can open them.

**What has to let it through**
1. **Windows Firewall.** When Job Radar runs **as administrator**, it opens
   port 80 in Windows Firewall itself (rule "Job Radar dashboard") and says so
   in its window. Otherwise the window shows the one command to run in
   PowerShell as administrator.
2. **Port 80 must be free.** IIS uses port 80 when it's installed. If so, Job
   Radar starts on 8080 instead and says so. To get port 80, stop or move IIS's
   site: IIS Manager → Sites → **Default Web Site** → Bindings (change 80 to
   another port) or **Stop**, then restart Job Radar.
3. **On a cloud server** (AWS, Azure, Google Cloud…), the address Windows
   knows (e.g. `10.x.x.x`) is private. From outside use the server's
   **public** address, the one you use for Remote Desktop, and allow port 80
   in the cloud's own firewall (AWS: EC2 → Instances → Security → security
   group → Edit inbound rules; often already open for IIS).

**Tailscale (optional)** is a free, encrypted private network between your
own devices, for when you can't open ports: install it on the server and your
PC with the same account, and the window prints a **through Tailscale**
address (`100.…`).

**Keep it safe on the internet**
- Set the administrator password **first**: on `/admin`, log in as `admin` (password typed
  twice) right after starting Job Radar, before anyone else does.
- Anyone who can reach the page can create an account; restrict or delete
  accounts on the **Users** page.
- The page uses plain HTTP, so passwords cross the internet unencrypted. Use
  only for accounts you'd accept that for, or put it behind HTTPS.
- `python3 -m jobradar.cli web --host 127.0.0.1` keeps it to this computer only.

### Accounts: administrator and users

Job Radar can be shared: each person has an account with their own profile,
Telegram account, job alerts, applications and conversations.

**Two separate pages**
- `http://<server>/`: **general users** log in or create an account here. Any
  name except `admin` (and a few reserved ones) is a general user.
- `http://<server>/admin`: the **administrator page**. Only the account
  `admin` can log in here, and `admin` can't log in on the user page.

**The administrator is `admin`.**
- **First login sets the password.** Until `admin` has a password, the first
  login on `/admin` chooses it (typed twice), and the page says so. Do this
  right after starting Job Radar, so no one else gets there first. The
  password isn't stored in the program or on GitHub, only (hashed) in your
  database. After that it's a normal login.
- Nothing logs in as admin automatically, not even on the server. Change the
  password under **Account** (top right), or reset it on the server with
  `python3 -m jobradar.cli admin-password`.
- Upgrading from a version where the administrator was `kof311`: that account
  becomes `admin`, with the same data and password.
- The administrator page is for **settings and management only**: the bot,
  job search, AI keys and the auto-apply switch, review queue, activity, and
  the **Users** page (with each user's sent count; the Overview counts
  everyone's applications). It has no Profile, Messages or Applications, and
  the administrator doesn't apply for jobs. To job-hunt
  yourself, create a general account on `/` like everyone else.
- The administrator has no Telegram login: public job channels are read
  through Telegram's public web preview, and each user links their own account.

**Users sign up themselves** (**Create account** on the login page) and are
logged in at once. A user only sees:
- **Profile**: the facts their résumé is made from;
- **My Telegram**:
  1. link their own Telegram account: their own **API ID** and **API hash**
     (free, from <https://my.telegram.org> → *API development tools*), then
     phone → code. The API ID/hash are kept next to their login file on the
     server (`sessions/user-<id>.app.json`), never in the database;
  2. link their alerts chat: **Link my bot chat** opens the Job Radar bot and
     sends `/start CODE`;
  3. see whether auto-apply is on for them;
- **Applications** and **Messages**: their own only.

Everything else (sites, keywords, AI keys, limits, the bot) is the
administrator's.

**What each user gets**
- Every job the shared search finds goes to their alerts chat too.
- With auto-apply on (the administrator's switch), each user with a linked
  Telegram account and a complete profile gets their own applications: a
  résumé made from *their* profile, sent from *their* Telegram account, with
  their own daily cap, cooldowns and "applied" notices.
- Users apply by Telegram only (sending email per user is not built yet,
  status.md A1), so postings that list only an email address are not applied
  to.
- Replies from recruiters show up in each user's own **Messages**.

**Managing accounts (Users page)**
- **Create** an account with a first password.
- **Restrict**: the user is logged out at once, can't log in, gets no alerts,
  and nothing is applied for them. **Allow** undoes it.
- **New password**: set a new password and log them out everywhere.
- **Delete**: removes the account, its profile, applications, conversations,
  résumés and Telegram login. The administrator can't be restricted or
  deleted.
- **Your own job-hunting data** (shown only when there is some): a profile,
  applications or conversations the administrator account still holds from
  before accounts existed. Pick a new username and password and click **Move
  to this account**: the profile, applications (with their résumé PDFs),
  queue, cooldowns and conversations move to that general account. Log in
  with it on `/` and link your Telegram there again.

**Security**
- Passwords are stored salted and hashed (PBKDF2), never as text.
- Sessions last 30 days, in a private cookie. Repeated wrong passwords are
  slowed down, and so are many sign-ups from one device.
- A user's Telegram login is stored on the computer that runs Job Radar, so
  whoever runs it could use it. The My Telegram page says so before anyone
  links an account.

**Your files** all live in one folder, `jobradar-data`, beside the program:

| File | What it is |
|---|---|
| `config.toml` | Settings and keys. Kept out of the database on purpose (spec DR-6), so sharing the database never leaks a key |
| `jobradar.db` | History: sent jobs, applications (with the message sent), your conversations with representatives, your profile, check history |
| `resumes/` | The résumé PDF made for each application (and the latest preview) |
| `fonts/` | Optional: a font for the résumé PDF, if your computer has no Chinese TrueType font |
| `jobradar-user.session` | Your Telegram login, if you logged in. Full access to your account: keep it private |
| `sessions/user-<n>.session` | Each user's Telegram login (same warning) |
| `resume.pdf` / `resume.txt` | Your résumé, if uploaded |
| `jobradar-web.token` | The dashboard's private session-cookie secret |

Older versions kept these files loose beside the program; they're moved into
the folder automatically the first time. You never need to open them, because
the dashboard manages them all.

**Backup and restore:** on the **Backup** tab (administrator page),
**Download backup** saves the settings and keys and the database (accounts,
profiles, applications, messages, history) as one `.zip`; résumé PDFs are made
again from the profiles. Users' Telegram logins aren't included (status.md
A2); they link them again. **Restore from a
backup…** puts it back; the files it replaces are moved to a
`before-restore-<time>` folder, never deleted. Without the dashboard:

```bash
python3 -m jobradar.cli backup                       # writes jobradar-backup-<date>.zip
```

```bash
python3 -m jobradar.cli restore jobradar-backup-20261126-0930.zip
```

## Running on Ubuntu (or another Linux server)

Job Radar is plain Python, so it runs on Ubuntu as it does on Windows.

**Easiest: the ready-built program.** In the repository's **Actions** tab,
open the latest *build-exe* run and download **jobradar-linux** (built on
Ubuntu 22.04; runs on 22.04 and newer, x86-64). Then on the server:

```bash
unzip jobradar-linux.zip                    # gives jobradar-linux-x86_64.tar.gz
tar -xzf jobradar-linux-x86_64.tar.gz
cd jobradar
sudo ./install.sh
```

Another port (if 80 is in use): `sudo ./install.sh 8080`. Later updates
keep the port you chose.

**Updating** is one command on the server:

```bash
sudo jobradar-update
```

It downloads the newest build from the repository's **latest** GitHub
release and reinstalls it, keeping your data, settings and port ("Already up
to date" if nothing changed; `--force` reinstalls anyway). The workflow
publishes that release after every successful build of the **main** branch;
to publish one from another branch, start the *build-exe* workflow by hand on
it (Actions → build-exe → Run workflow). `install.sh` puts the program in `/opt/job-radar` (data in
`/opt/job-radar/jobradar-data`), installs the Chinese résumé font, and runs it
as a systemd service on port 80 that starts at boot (log:
`journalctl -u jobradar -f`; check it answers with
`curl -sI http://localhost:<port>/`). Running it again with a newer download updates
the program and keeps your data. Moving from Windows: stop the service
(`sudo systemctl stop jobradar`), copy your `jobradar-data` folder over
`/opt/job-radar/jobradar-data`, then `sudo systemctl start jobradar`. Without
the installer, `./jobradar` also runs by hand (on port 8080 unless started as
root), with its data folder beside it.

**From the source code** instead:

**1. Python 3.11 or newer.** Ubuntu 24.04 has 3.12. Ubuntu 22.04 ships 3.10,
so install 3.11 there and use `python3.11` instead of `python3` below.

```bash
sudo apt update
sudo apt install -y git python3 python3-venv fonts-wqy-zenhei
# Ubuntu 22.04 only:
sudo apt install -y python3.11 python3.11-venv
```

`fonts-wqy-zenhei` is the Chinese font embedded in résumé PDFs (Noto CJK
can't be used: its fonts are CFF-based).

**2. The program and its own Python environment.**

```bash
sudo mkdir -p /opt/job-radar && sudo chown $USER /opt/job-radar
git clone https://github.com/nobugawakof/job-radar.git /opt/job-radar
cd /opt/job-radar
python3 -m venv .venv
.venv/bin/pip install telethon        # only needed for users' Telegram logins
```

Moving from Windows? Copy the whole `jobradar-data` folder to
`/opt/job-radar/jobradar-data` (or use **Backup → Download / Restore**).

**3. Port 80.** Linux lets only root use ports below 1024. The systemd
service in step 5 gets port 80 by itself (`AmbientCapabilities`). To use
port 80 when you start it by hand, allow this Python once:

```bash
sudo setcap 'cap_net_bind_service=+ep' "$(readlink -f /opt/job-radar/.venv/bin/python)"
```

or do nothing, and Job Radar uses port 8080 (it says so in its log). Open
the port in the firewall, and on a cloud server in its security group too:

```bash
sudo ufw allow 80/tcp      # or 8080/tcp
```

**4. Try it.**

```bash
cd /opt/job-radar
.venv/bin/python -m jobradar.cli --config /opt/job-radar/jobradar-data/config.toml web --no-browser
```

Open `http://<server address>/admin` and set the administrator password.

**5. Keep it running** (starts at boot, restarts after a crash) with a
systemd service. Create `/etc/systemd/system/jobradar.service`:

```ini
[Unit]
Description=Job Radar
After=network-online.target
Wants=network-online.target

[Service]
User=YOUR_USER
WorkingDirectory=/opt/job-radar
ExecStart=/opt/job-radar/.venv/bin/python -m jobradar.cli --config /opt/job-radar/jobradar-data/config.toml web --no-browser
AmbientCapabilities=CAP_NET_BIND_SERVICE
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Then:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now jobradar
journalctl -u jobradar -f        # the log (what the Windows window shows)
```

After updating the code (`git pull`), run `sudo systemctl restart jobradar`.
If you used `setcap`, run it again whenever the system's Python is
upgraded.

The Windows `.exe` and the Linux program are built by the same workflow
(`.github/workflows/build-exe.yml`); the Linux job also runs all tests and
checks that the built program starts and serves the dashboard.

## Quick start — command line

Requires Python 3.11+. Nothing to install.

```bash
# 1. Configure — just fill in the two Telegram lines; the rest has defaults
mkdir -p jobradar-data && cp config.example.toml jobradar-data/config.toml   # edit the two Telegram lines

# 2. Check the wiring
python3 -m jobradar.cli test-telegram

# 3. Run one cycle now…
python3 -m jobradar.cli run

# 4. …or run forever at the configured interval
python3 -m jobradar.cli serve
```

There is a **single** config file — `jobradar-data/config.toml`, copied from
`config.example.toml`. Everything lives in it: your `telegram_bot_token` and
`telegram_chat_id`, the sites to search, filters, and any API tokens. Create the
bot with **@BotFather** for the token; to find your chat id, message the bot once
and open `https://api.telegram.org/bot<TOKEN>/getUpdates` and read
`message.chat.id`.

`config.toml` is git-ignored so your token is never committed — keep the file
private. If you'd rather not keep secrets in a file, leave them blank and set
environment variables instead (they override the file):

```bash
export JOBRADAR_TELEGRAM_BOT_TOKEN=123456:ABC...
export JOBRADAR_TELEGRAM_CHAT_ID=987654321
```

## Commands

| Command | Does |
|---|---|
| `web [--no-browser]` | Open the dashboard (port 80, reachable from other computers; `--host 127.0.0.1` = this computer only) |
| `run` | One collection cycle → one Telegram digest |
| `serve` | Loop forever, running every `run_interval_hours` |
| `sources` | List configured sources and their state |
| `test-telegram` | Send a test message to the configured chat |
| `telegram-login` | Log **your own** Telegram account in, once (for auto-apply) |
| `test-apply [--posting FILE] [--send]` | Draft an application for a sample (or real) posting; `--send` delivers it to yourself |
| `resume [--posting FILE] [-o FILE]` | Make your résumé PDF from your profile (tailored to a posting, with AI) |
| `admin-password` | Set or reset the administrator (admin) password |
| `applications` | List recent auto-apply results, the queue, and any paused channel |

## Sources

**On the dashboard:** Job search → **Sources**. Paste one or more links,
one per line, and click **Add**, for example:

```
https://t.me/webjobs_Ari
https://v2ex.com/go/jobs
https://remoteok.com/remote-dev-jobs.rss
```

Each link gets a row saying what Job Radar will read it as (Telegram channel,
V2EX, Reddit, Hacker News, feed, or web page), whether it's working
(working / failed checks / switched off, with **turn back on**), and a
**Remove** button. A link that can't be read (an invite link, BOSS直聘,
LinkedIn…) isn't added; the page says why. Changes are saved at once and
used from the next check. With no sources at all, three built-in ones are
used (Hacker News, We Work Remotely, Bluesky).

**Jobs from sites Job Radar can't read** (WeChat, Xiaohongshu, BOSS直聘,
LinkedIn… anything behind a login): two ways in.

- **Forward them to the bot.** In Telegram, forward or paste the job's text
  to the Job Radar bot (from the admin's chat or a user's linked chat). The
  bot answers "Got it", and at the next check the job goes through the same
  filters, AI check, alerts and auto-apply as any other. Messages from chats
  that aren't linked are refused.
  **Links work too, when the page is public**: share a WeChat 公众号 article
  (`mp.weixin.qq.com/s/…`) or any public job page to the bot and it opens
  that one page right away and replies "Opened the link: <title>". Links to
  sites that need a login (Weibo, Douyin, Xiaohongshu, Zhihu, QQ, BOSS直聘,
  LinkedIn…) and pages that answer with a bot check (e.g. WeChat's 环境异常)
  get "couldn't read that link (…)", so forward the text instead. Job Radar
  never logs in to those sites or tries to pass their checks.
- **Job-alert emails.** Subscribe to job alerts on those sites with your own
  account, then fill in **Job search → Job-alert emails** (mail server, email
  address, and an app password; for Gmail `imap.gmail.com` and an
  [App Password](https://myaccount.google.com/apppasswords)). Each check reads
  the last few days of email read-only (nothing is marked read, moved or
  deleted) and turns each job link in an alert into its own job. The password
  is kept in `config.toml` like the other keys (`imap_host`, `imap_port`,
  `imap_user`, `imap_password`, `imap_folder`, `imap_days`). Use a mailbox
  that mostly gets job alerts: other emails with job-like links are read too
  (the filters and the AI check then drop what doesn't fit).

Job Radar doesn't log in to those sites, solve their CAPTCHAs or copy their
request signatures: that breaks their terms and, in China, can be illegal.

**In `config.toml`** the same list is the `en` array (an older `cn` array is
still read, and the dashboard folds it into `en` when you save). Each URL is
turned into the right kind of source automatically:

```toml
en = [
  "news.ycombinator.com",     # HN "Who is hiring?" monthly thread
  "weworkremotely.com",
  "reddit.com/r/forhire",     # needs reddit_client_id/secret below
]
cn = [
  "v2ex.com",                 # V2EX 酷工作 + 远程
  "ruby-china.org",
]
```

**Telegram job channels:** add `t.me/<channel>` (or `@channel`) under
**Sources**. Public channels are read through Telegram's public web preview
(`https://t.me/s/<channel>`, the page anyone can open in a browser), so no
Telegram login is needed; Job Radar reads up to about 100 recent posts per
check. A channel whose owner turned the preview off, or a private one, can
only be read if your bot is added to it (as an admin). Your bot's messages
are read by a single background "inbox" that remembers its place, so nothing
is read twice or missed when many arrive. (An older setup with a Telegram
login in `telegram_session_path` still reads channels through it.)

Job Radar recognises common domains (Hacker News, WeWorkRemotely, V2EX, Ruby
China, Reddit `/r/<sub>`, X/Twitter, Bluesky, PTT boards, 电鸭 Eleduck,
程序员客栈 Proginn, 码市 Codemart) and maps them to the correct collector:

- **PTT** (`ptt.cc/bbs/Soft_Job`, or any board): the board's public Atom feed.
- **X (Twitter)**: paste an X **search link** (search on x.com, then copy
  the address, e.g. `https://x.com/search?q=招聘 远程 web3`) to search those
  exact words, or an **account link** (`https://x.com/remoteok`) for that
  account's posts. Each link is its own search; plain `x.com` uses a general
  English "hiring developer" search. Retweets are skipped. It needs a
  **paid X API plan** (X's free plan can't read posts; check current prices
  at developer.x.com): paste the plan's **Bearer token** in **Job search → X
  (Twitter)**. To save the plan's monthly read limit, each check reads only
  posts newer than the last check, at most 25 per search, and every search
  excludes South Asia at X's side (`-India -Pakistan -LPA -Bangalore …`, see
  `EXCLUDE` in `collectors/twitter.py`), so those posts aren't even read.
  Recent search reaches back 7 days.
- **Douban groups** (`douban.com/group/<id>`) and **Baidu Tieba** forums
  (`tieba.baidu.com/f?kw=<name>`): the newest topics of a public group or
  forum, read like the sites below (best effort; other Douban pages need a
  login and can't be added).
- **电鸭 `eleduck.com`, 程序员客栈 `proginn.com`, 码市 `codemart.com`**: no
  feed, so Job Radar opens the list page (the address you paste, or the
  site's home / project list), follows up to 10 links that look like single
  posts, and reads each one. Best effort: it follows robots.txt, and if the
  page is built by JavaScript (no post links in it) or keeps failing, the
  source switches itself off after three checks and you're told. Paste a
  category page (e.g. 电鸭's 招聘 category) to narrow it. If a site answers
  with a bot check (验证码 / CAPTCHA) instead of the post, that page is never
  passed on as a job; Job Radar doesn't try to pass bot checks, and a site
  that keeps answering with one switches itself off.

 An unknown URL that looks like a feed (`.rss` / `.xml` / `.atom` /
`/feed`) is fetched as RSS; anything else is a best-effort scrape. If both `en`
and `cn` are empty, three built-in sources are used (Bluesky, Hacker News,
WeWorkRemotely).

All API tokens go in `config.toml` (see the token section of
`config.example.toml`) — no environment variables needed. Some sources need one:
`reddit.com` needs `reddit_client_id` / `reddit_client_secret`, and `x.com` needs
`x_bearer_token` (a **paid** X API plan). **Facebook and TikTok are not
supported**: neither offers a usable way to search public job posts.

**Advanced:** for a specific RSS feed or scrape target the URL lists don't cover,
add `[[sources]]` blocks — they're used *in addition to* `en`/`cn`:

| Type | Tier | Config keys | Notes |
|---|---|---|---|
| `bluesky` | A | `query` | Public AT Protocol API, no key |
| `hn` | A | `query`, `classifier_prior` | Reads the monthly "Who Is Hiring" thread |
| `rss` | A | `url` | Any RSS/Atom feed |
| `reddit` | A | `subreddit`, `listing` | Set `reddit_client_id` / `reddit_client_secret` in config |
| `twitter` (`x`) | A | `query` | Set `x_bearer_token` in config — **requires a paid X API plan** |
| `telegram` | A | `channel` | Or just add `t.me/<channel>` / `@channel` under Sources. Reads public channels through the web preview (no login); otherwise only channels your bot was added to |
| `scrape` | B | `url`, `block_pattern` | Best-effort HTML; expected to break |
| `listing` | B | `url`, `link_pattern`, `max_posts` | List page → up to 10 post pages (电鸭, 程序员客栈, 码市); best effort |

### Chinese (and other non-English) jobs

The classifier, remote detection, and keywords understand **Chinese** as well as
English — a post like "招聘后端工程师，全球远程" is detected, and the keyword
`backend` also matches `后端` (likewise `前端`, `全栈`, `远程`, `算法`…). Just add
Chinese sites to the `cn` array (V2EX, Ruby China ship as sensible defaults).
Duplicate detection reads Chinese too: the same job cross-posted to two V2EX
nodes, or reposted with a small edit, arrives once. Two different jobs that
merely share a tech stack ("Golang", "AI") are kept apart.

Note: big Chinese job sites like BOSS直聘 (zhipin), 拉勾 (lagou), 猎聘 (liepin),
智联 (zhaopin), Weibo, Douban, and LinkedIn are **not scrapable** — they're
JavaScript-rendered and behind bot-blocking login walls, so no free method
reaches their listings. Listing one in `en`/`cn` just logs a skip. Sites that
publish an RSS feed (V2EX, Ruby China, …) work with no keys.

Tier A is expected to work. Tier B is best-effort: it's fetched politely (honest
`User-Agent`, rate-limited, respects `robots.txt` / HTTP 429), and if it breaks
three runs in a row it auto-disables itself and pings you on Telegram. Adding a
new source is one class implementing the `Collector` interface.

A transient HTTP error (including a one-off `403`) is treated as a retryable
failure, not a permanent block — a single blip won't kill a source. If a source
does get disabled after repeated failures, turn it back on from the dashboard
(**Job search → Sources**, "turn back on"). To reset everything, delete `jobradar.db`;
you'll only risk re-sending recent postings once.

The **HN** source specifically reads the current monthly *"Ask HN: Who is
hiring?"* thread and returns its top-level comments — the real job posts — so
titles and locations come out clean and you don't get discussion comments or
job-seeker posts.

## Optional AI extraction

Off by default — **the bot works fully without it.** When on, each posting
*about to be sent* is enriched into cleaner fields plus separate
**Responsibilities / Requirements** lists — the parts rule-based parsing can't
reliably split out of free-form text.

**The AI is also the final check.** In the same call it decides whether the
job really matches your search, and drops it when it doesn't:
- not an employer hiring (job seekers, "for hire" freelancers, ads);
- the role is in another field (sales, marketing, recruiting, support…) and a
  keyword like "AI" or "backend" only appears in passing (the company's
  product, its tech stack);
- it clearly breaks a filter: on-site/hybrid when you want remote, hiring
  only outside your regions, pay clearly below your monthly floor.

It judges against your keywords, "Never send" words, remote switch, regions,
salary floor and, best of all, **Job description (AI check)** on the Job
search tab (`ai_match_description`), e.g. "Backend or full-stack developer
(Python, Go, Node.js), remote. No sales, marketing or support roles." Missing
information is never a reason to drop a job, and when the AI is unsure or
unavailable the job is kept. Each dropped job is logged on the Activity tab
with the AI's reason.
Keyword filters alone can't tell what a job is mainly about, so with AI off
loosely related jobs do get through. Two providers:

**Google Gemini — has a free tier** (recommended). Get a key at
[aistudio.google.com/apikey](https://aistudio.google.com/apikey):

```toml
use_ai         = true
ai_provider    = "gemini"
ai_model       = "gemini-2.5-flash"
gemini_api_key = "AIza..."
```

**Claude (Anthropic) — paid**, needs credits at console.anthropic.com:

```toml
use_ai            = true
ai_provider       = "claude"
ai_model          = "claude-haiku-5-5"   # cheaper, or "claude-opus-5-5"
anthropic_api_key = "sk-ant-..."
```

**OpenAI-compatible (DeepSeek, Qwen…)**: any service with an OpenAI-style
chat API. Choose **OpenAI-compatible** on the AI tab, paste its key, and
leave the server address empty for DeepSeek (`https://api.deepseek.com`,
model `deepseek-chat`), or enter another, e.g. Alibaba Qwen's
`https://dashscope-intl.aliyuncs.com/compatible-mode/v1` with model
`qwen-plus`:

```toml
use_ai         = true
ai_provider    = "openai"
openai_api_key = "sk-..."
ai_base_url    = ""            # empty = DeepSeek
ai_model       = ""            # empty = deepseek-chat
```

Everything works the same (final check, fit score, tailored résumés, résumé
import from pasted text), with the same no-invention checks on résumés. It
can't read PDF files, so importing a résumé needs its text.

**Where the AI works:** the Claude and Gemini APIs aren't offered in
mainland China or Hong Kong. A server there gets `403 Request not allowed`,
and each check then sends one alert ("AI check unavailable this run…") and
lets the filters decide alone. Either run Job Radar on a server in a
supported region (for example AWS Singapore, `ap-southeast-1`, or Tokyo),
or choose OpenAI-compatible with a provider that serves your server's
region.

The API is called only for postings that already passed the filter and dedup (at
most once each), and any failure — no key, network error, refusal, rate limit —
silently falls back to the rule-based fields, so it never breaks a run. Gemini's
free tier is rate-limited but comfortably handles a personal bot's volume. The
core app still needs no third-party packages; both AI calls go over stdlib
`urllib`.

## Auto-apply (optional)

Off by default. When on, the bot doesn't just tell you about a job: it sends
the hiring contact a short application message with your **résumé PDF**
attached. Postings that name a **Telegram handle** get the message from **your
own Telegram account**. Postings that only give an **email** get an email.

```
delivered posting ─▶ names a contact? ─▶ passes apply gates? ─▶ AI fit score ≥ threshold?
   ─▶ draft (Chinese by default) ─▶ dry_run: show it to you   |   auto: send + résumé
   ─▶ record (never the same posting twice, never the same person twice in 30 days)
   ─▶ a conversation with that person opens in the dashboard's Messages tab
```

### Set it up

1. **Your profile → your résumé.** Each user, logged in on `/`, enters their
   details on the **Profile** page; Job Radar makes the résumé PDF from them
   (see [Résumés made from your profile](#résumés-made-from-your-profile)).
2. **AI (recommended).** Set `use_ai = true` and a Gemini or Claude key (see
   above). For each posting the AI scores how well your résumé fits (0–100) and
   writes a short, specific message. It uses only facts from your résumé, in
   your message language (below). Only near-perfect matches are applied to: a
   fit score of at least **90/100** (`apply_min_score`; a lower value is raised
   to 90). The score is judged from the profile exactly as the user entered it,
   **before** any résumé is made, so tailoring can't raise it: a job that
   scores below 90 gets no résumé and no application, and most jobs you're
   sent will not be applied to. Only jobs that pass get a résumé tailored to
   them. On the dashboard, auto-apply
   needs AI. (Without AI, `apply_keywords` in `config.toml` is required and every
   application uses the fixed template, `apply_template_zh` / `apply_template`.)
3. **Telegram account** (for Telegram contacts). A bot can't message people who
   never started it, so each user links their own account under **My
   Telegram** (their own API ID/hash from <https://my.telegram.org>, then
   phone → code). On the server, install Telethon:
   ```bash
   pip install telethon
   ```
   Command line, for a single-user setup: put `telegram_api_id` /
   `telegram_api_hash` in `config.toml` and run once:
   ```bash
   python3 -m jobradar.cli telegram-login
   ```
   It asks for the code Telegram sends you (and your 2FA password, if set) and
   saves `jobradar-data/jobradar-user.session`. **Keep that file private: it gives full access
   to your Telegram account.** It's git-ignored.
4. **Email** (`smtp_*` settings in `config.toml`): only used by the
   command-line `test-apply --send` and older single-user setups; the
   dashboard no longer shows it, since users apply by Telegram. For Gmail, use
   `smtp.gmail.com:587` with an
   [App Password](https://myaccount.google.com/apppasswords).
5. **Check the wiring:**
   ```bash
   python3 -m jobradar.cli test-apply            # prints the draft
   python3 -m jobradar.cli test-apply --send     # sends it to YOU
   ```
   `--send` delivers it to your Telegram *Saved Messages* and your own inbox,
   so you see exactly what a hiring manager would get. Use `--posting job.txt`
   to draft against a real posting.

### Résumés made from your profile

You don't need a résumé file. On the **Profile** page you enter:

| Required | Optional |
|---|---|
| Name, job title, education (at least one school) | Speciality (shown after the title), gender, date of birth, location, phone, email, professional summary, technical skills, work experience (role, company, team/area, dates, points), key projects (name, tech stack, points), languages |

Each application then gets a **PDF résumé made for that job**, in this order:
name → job title · speciality → 职业概述 (professional summary) → 技术技能
(technical skills) → 工作经历 (work experience) → 重点项目 (key projects) →
教育背景 (education) → 语言能力 (languages). Sections you leave empty are left out.

The layout follows a classic Chinese tech résumé: US Letter, navy headings with a
rule under each, "Role — Company" with the dates on the right and the team or
area in italics below, bullet points, ◆ before each project with its tech stack
in grey, education on one line, languages on one line ("中文：母语 ｜ 英语：专业工作级").
Skills lines are kept exactly as you type them; "Label: …" makes the label bold.
A real bold font is used when your computer has one (e.g. Microsoft YaHei Bold).

- **With AI on**, the AI writes the introduction and, for each job post, picks
  and orders what's most relevant and polishes the wording, in your message
  language (Chinese by default).
- **It never invents anything.** For every skill and bullet point the AI must
  quote the text on your Profile page it came from. Job Radar checks the quote,
  and checks that any number (300万 → 3M is fine; a new "12" is not) is in it.
  Anything that fails the check is replaced by your own wording. Employers,
  schools and dates always come straight from your profile, and the AI never
  sees your phone, email, birth date or gender.
- **No promotions, no bigger roles.** Job titles and names stay exactly as you
  wrote them; they're only translated when the résumé is in another language,
  and a translation can't add seniority (工程师 never becomes "Senior Engineer").
  A rewritten point can't claim more responsibility than yours does: "参与开发"
  may become "helped build", never "led"; "used Kafka" never becomes "designed
  the Kafka layer". Same for the summary.
- **Skill check (no AI).** Job Radar lists the skills a post names and sorts
  them into: in your skills / shown in your experience / missing. Dry-run and
  "applied" notices show the match (🔎 技能匹配 5/7（71%）) and the dry run lists
  what's missing; the Preview shows all three groups. Missing skills are never
  put on the résumé, and the AI is told so. If you do have one, add it to your
  profile.
- **Newest job first.** Work experience is sorted by start date (2021.07,
  2021年7月, Jul 2021 and 2021 all work). If a job has no start date, your order
  is kept.
- **Paper and length.** US Letter, as in the sample. The AI aims for about
  2–3 pages, keeping the bullets most relevant to the job when a history is
  long; you're warned when a résumé runs past 3 pages. (`resume_page_size` and
  `resume_max_pages` in `config.toml` change these.)
- **Without AI**, the résumé is your profile as you typed it, nicely laid out.
- **Preview** on the Profile page makes it now (paste a job post to see the
  tailored version). In dry run, every draft also comes with the résumé it
  would send, and **Applications** links to the résumé each application sent.
- **Fill in from an existing résumé:** the AI copies the facts from a PDF into
  the fields for you to check. Nothing is saved until you press Save.
- **Files:** `jobradar-data/resumes/<job>/陈美_简历.pdf` (`Mei_Chen_Resume.pdf`
  in English). Your profile itself is stored in `jobradar.db` (`profile` table),
  so it's in your backups. The generated PDFs aren't; they can be made again.
- **Fonts:** Chinese text needs a Chinese font *embedded* in the PDF, so it
  looks right on any phone. Job Radar finds one on your computer (Windows:
  Microsoft YaHei / SimHei / SimSun; macOS: STHeiti; Linux: WenQuanYi) and
  embeds only the characters used (a résumé is ~50–100 KB). If none is found,
  put a `.ttf`/`.ttc` file in `jobradar-data/fonts`, or set `resume_font_path`.
  Only TrueType fonts work (not CFF-based `.otf` such as Noto Sans CJK).
- If a résumé can't be made (for example, no font), your uploaded PDF is sent
  instead; with neither, nothing is sent.

```bash
python3 -m jobradar.cli resume                       # your general résumé
python3 -m jobradar.cli resume --posting job.txt -o tailored.pdf
```

### Message language: Chinese by default

Applications, replies the AI writes, and the notices in your bot chat are in
**Chinese (简体中文)** unless you change it in `config.toml`:

```toml
message_language = "zh"     # "zh" (default) | "en" | "auto" = the job post's language
```

With `zh` the AI writes in Chinese even for English postings, keeping technical
terms (Go, Kubernetes…) as they are. Without AI, `apply_template_zh` /
`apply_email_subject_zh` are used for Chinese and `apply_template` /
`apply_email_subject` for English. Both are editable in the dashboard.

### Semi-auto: no Telegram login needed

With **Semi-auto** (`apply_mode = "semi"`), Job Radar does everything except
the sending: it checks the fit (90+), makes the tailored résumé and writes the
message, then puts them in the user's own **bot chat**:

1. a message with the job, the recipient and the ready text (tap it to copy),
   and an **Open chat with @recruiter** button;
2. the résumé PDF, to forward.

The user taps the button, pastes the text, and forwards the PDF. For a job
that only gives an email address, the message shows the address and subject
instead. Users need a complete Profile and a linked **alerts chat** (My
Telegram → Link my bot chat), but no Telegram login and no API ID/hash. Each
job is handed over once, the same recruiter isn't handed over again within the
cooldown, and the daily cap counts these too. The Applications tab lists them
as "Sent to you to forward".

In **Auto**, users who haven't linked their Telegram account get semi-auto
instead, so nobody is left out while they can't get an API ID.

### Dry run first, then go live

```toml
apply_mode = "dry_run"
```

In dry run, everything happens (gates, AI scoring, drafting, the daily cap)
except contacting anyone. Each draft shows up in your bot chat as
**📝 演练 — 将会投递（匹配度 82/100）** (English: *📝 DRY RUN — would apply*) with the recipient, the reason, and the
full text. Run it for a few days; if a draft isn't one you'd send, add the
role to **Exclude** on the Job search tab (or `apply_exclude_keywords` in
`config.toml`). Then:

```toml
apply_mode = "auto"
```

Each real application is followed by **✅ 已投递，通过 Telegram @…** (*Applied via Telegram*) in your bot
chat. `applications` lists everything that was sent, skipped (low fit /
cooldown) or failed, and why. Postings you saw in dry run aren't re-sent when
you switch, but going live doesn't reuse dry-run cooldowns, so new postings
from the same contacts are fair game.

### Who gets messaged, and the safety rails

- **Only an explicit application contact.** That means a `t.me/<user>` link,
  `Telegram: @user` / `TG @user` / `电报 @user`, or, for posts that came from a
  Telegram channel, `Contact/DM/联系 @user`. A bare `@name` on X, Bluesky or
  Reddit is that site's handle and is ignored. Bots, the channel itself, and
  no-reply addresses are never contacted. The recipient always comes from these
  rules, never from the AI.
- **Once per posting, once per person.** No follow-ups, and no second message
  to the same contact within `apply_contact_cooldown_days` (30 by default),
  even for a different job.
- **Daily cap and pacing.** At most `apply_daily_cap` (10) per rolling 24 hours,
  with a random 45–120 s gap between sends. Anything over the cap waits in a
  queue for the next run and is dropped once it's older than
  `apply_max_age_days`.
- **Back off on the first warning.** If Telegram reports flood limits
  (`PEER_FLOOD` / `FLOOD_WAIT`), Telegram applying pauses (24 h for
  `PEER_FLOOD`), you get an alert, and postings that also list an email go by
  email instead. Check **@SpamBot** in Telegram if you see this.
- **Crash-safe.** Each application is committed to the database the moment
  it's sent, so a crash or a closed laptop can't make it apply twice.

> **Know the risk.** Telegram restricts accounts that message many strangers,
> and new accounts are flagged fastest. Keep the cap low, use an account with
> some history, and don't lower the cooldown. Applications are sent in your
> name, so read your dry-run drafts before switching to `auto`.

### Conversations with representatives (Messages tab)

Every application that's actually sent opens a **conversation**, one per
representative (Telegram account or email address), so everything you've said
to one recruiter is in one thread, even across several jobs.

- **It's your real Telegram chat.** Applications are sent from your own account,
  so the whole history lives in Telegram, and you can carry on from your phone
  as usual. Job Radar *mirrors* each chat: every check (and every 5 minutes
  while the dashboard is open, or **Check for replies**) it reads the new
  messages in those chats, both their replies and anything you sent from your
  phone. It only reads chats with people it applied to, never your other chats.
- **New replies** show a badge on **Messages** and a 💬 notice in your bot chat
  (*“Anna Li 回复了你（后端工程师）…”*).
- **Reply from the dashboard.** Type in the box under a thread (Ctrl+Enter
  sends). Telegram replies go from your account, so they also appear in
  Telegram. Email replies go by SMTP with `Re: <subject>`.
- **Stored** in `jobradar.db`: the `conversations` table (one row per
  representative) and `messages` (each message, in or out, with the job it was
  about). The text of every application is also kept in `applications.message`,
  including dry-run drafts, and is shown under **Applications**.
- **Email replies aren't read yet.** That would need IMAP; read them in your
  mailbox. Your sent email (and dashboard replies) do appear in the thread.

Coverage: most HN, WeWorkRemotely and Reddit posts ask you to apply through a
web form, and those aren't automated. Auto-apply only covers posts that give a
Telegram contact or an email address.

## Build a standalone executable (.exe)

You can package Job Radar as a single double-clickable file so it runs without a
Python install.

```bash
python build.py          # produces dist/jobradar (or dist/jobradar.exe on Windows)
```

PyInstaller doesn't cross-compile — run `build.py` **on Windows** to get a
`.exe`. If you don't have a Windows machine, the included GitHub Actions
workflow (`.github/workflows/build-exe.yml`) builds it on a `windows-latest`
runner and uploads `jobradar-windows` (the `.exe` + `jobradar-data/config.toml`) as a
downloadable artifact on every push, or from the Actions tab via "Run workflow".

Double-click the `.exe` and the dashboard opens in your browser, where you
set everything up. Settings, history and your résumé are stored in the
`jobradar-data` folder beside the executable. It holds your tokens, so keep it
private. To run headless instead (for example on a server), use
`jobradar.exe serve` with a hand-written `jobradar-data/config.toml`.

## Filtering

First, the classifier drops anything that isn't an actual employer job post —
job-seeker / "求职" posts, "求内推" referral-begging, coffee-chat and
career-advice threads, laid-off venting, freelancer-for-hire ads — so a post like
"「求助帖」5 年前端又被裁…" never reaches you. What survives then passes through
these stages, in order; a posting must pass all the ones you've configured:

0. **A way to apply** — a post must say how to apply: a Telegram contact
   (`@name`, `t.me/name`), an email, a link to apply, or a messenger ID
   (微信 / VX / QQ / WhatsApp…). Posts on social sites and forums (Telegram,
   X, Reddit, V2EX, PTT, Douban, Tieba, 电鸭, HN, forwarded text) without one
   are dropped at once, before Review, the AI check and alerts ("no contact"
   in the last check's counts); a job-board page (We Work Remotely, links
   from job-alert emails) is itself where you apply. Jobs already waiting in
   Review without a way to apply are cleared at the next check. On X, the
   search itself only returns posts with a link or an @mention.
   **Blocklist** — `exclude_keywords` drops whole role categories you never
   want (e.g. `["marketing", "growth", "sales", "市场推广", "用户增长"]`), even
   when the post matches a wanted keyword. Use it for "engineering only" so a
   marketing post that says "data-driven" doesn't sneak in via the `data`
   keyword. Empty = nothing blocked.
1. **Keyword** — case-insensitive, variant-aware (`fullstack` also matches
   `full-stack` / `full stack`, `backend` also matches `后端`). At least one
   keyword must match. An empty `keywords` list means "send everything".
2. **Remote** — always on: on-site/hybrid roles are dropped;
   explicit-remote and unknown-arrangement roles pass.
3. **Region** — the hiring area is fixed to **Greater China** (mainland,
   Hong Kong, Macau, Taiwan) and **Southeast Asia**, plus remote-worldwide
   jobs; the dashboard has no region setting. The rule:
   - **Posts written in Chinese** are kept: they almost always hire in that
     area. One that clearly names somewhere else (工作地点：美国…) goes to
     **Review**.
   - **English posts** are kept only when they name a place in the area or
     say worldwide. One that doesn't say goes to **Review** (always: an old
     "send" or "drop" choice in `config.toml` is ignored); one clearly
     elsewhere ("US only", "Berlin", "Bhopal") is dropped. With no place
     named, a flag emoji (🇮🇳) or a pay currency used in one country (₹ / LPA,
     PKR, BDT, ₦) counts as the place.

   You decide on everything in Review (dashboard tab or the bot's ✅/❌
   buttons) before it's sent. To use another area, set `regions` in
   `config.toml` (an empty list means the default area) and
   `chinese_posts_local = false` to judge Chinese posts like English ones.

   How places are matched: `regions` holds countries, cities or groupings (e.g.
   `["Malaysia", "APAC"]`, `["Germany"]`, `["中国"]`). A job passes if it hires
   **worldwide** or its hiring area **overlaps** yours.
   Places are compared as sets of countries, so `Germany` matches "EU only",
   "Europe", "EMEA" and "Berlin". Likewise `Malaysia` matches "APAC",
   "Southeast Asia" and "Kuala Lumpur", and `中国` matches 国内, 北京 and
   "Shanghai". A job limited to somewhere else ("US only", "Remote (LATAM)") is
   dropped. The built-in list of countries, major cities and groupings (EU,
   EEA, Europe, EMEA, DACH, Nordics, CEE, APAC, Asia, Southeast Asia, Greater
   China, ANZ, North America, LATAM, Americas…) lives in `jobradar/places.py`.
   Anything it doesn't know, like "Bay Area North", is matched as plain text.
   A city you type also matches jobs open to its whole country.
   **Jobs that don't say where they hire** are never silently dropped. By
   default (`unknown_location = "review"`) Job Radar asks you. Once per check,
   one Telegram message lists them with a ✅ / ❌ button pair each: ✅ sends you
   the job, and queues it for auto-apply if that's on; ❌ skips it for good.
   The dashboard's **Review** tab offers the same choice and shows the post.
   Unanswered jobs expire after `review_expiry_days` (14). If you keep skipping
   one source's jobs, the Review tab suggests switching it off. Prefer not to
   be asked? Set `unknown_location = "send"` to get them marked "📍 Location:
   not stated", or `"drop"` to drop them. On-site and hybrid jobs whose place
   isn't recognised are dropped, since an office is somewhere specific.
   A job counts as **hire-from-anywhere** only when the post says so about
   the job: "Remote (Worldwide)", "work from anywhere in the world",
   "Location: Global", 全球远程, 工作地点不限. Company descriptions like "a global
   fintech", "customers worldwide" or 全球领先 don't count. Neither does anything
   limited to a place: "anywhere in the US", "Remote within Canada", "US only",
   "must be based in the UK", 国内远程. On-site and hybrid jobs never count.
4. **Salary** — set `min_salary_usd_month` to drop jobs whose stated pay is
   below your floor, in **US dollars a month**. Monthly pay (月薪) is compared
   as stated, without spreading a 13th/14th month (14薪) over the year; yearly,
   daily and hourly pay is converted to a month (a year ÷ 12, 260 working
   days, 2,080 hours). Other currencies are roughly converted. An older
   yearly `min_salary_usd` is read as a twelfth of it. Job Radar reads:
   - **Currencies:** $, €, £, HK$, S$, A$, C$, NT$, RM, ₱, ₹, ¥/￥, and codes
     like HKD, SGD, CNY or MYR. ¥ is yuan or yen depending on where the job is.
   - **Chinese formats:** 月薪 20-30K, ·14薪 or 16薪 (paid months per year),
     年薪 50-80万, 2万/月, 待遇 15k-25k, 元, 港币.
   - **Pay periods:** /hour, /day, "day rate", /month, p.a.

   It ignores numbers that aren't pay: funding ("raised $20M", "Series A"),
   percentages, 401k, years and team sizes. When the period can't be told
   ("Salary: $8,000"), the job isn't judged on pay rather than guessed at.
   Jobs that don't state a salary pass too, unless you set
   `require_salary = true`, which only sends jobs that state one. Leave
   `min_salary_usd_month = 0` and `require_salary = false` to skip this stage.
   Exchange rates are approximate (`jobradar/salary.py`).

Postings older than `max_posting_age_days` (default 15) are skipped as well.

## Duplicates and reposts

The same job is sent once, even when it's cross-posted to several sources in
the same run (one message lists every source) or **reposted later with small
edits**, like next month's HN thread, a bumped salary, or a cross-post with a new
title. To catch reposts, the bot keeps a compact similarity signature of each
job it sent for `repost_window_days` (default 60; `0` turns it off). A job that
keeps being reposted keeps being recognised, because each repost refreshes the
memory.

Two postings are never treated as duplicates when their titles name clearly
different roles, such as *Junior* vs *Senior*, *Backend* vs *Frontend*, or 初级 vs
高级, even if they share most of their text (a company's boilerplate). A
complete rewrite of the same job can't be recognised and will arrive again.

## Delivery

Each matching posting is sent as its **own Telegram message** (not a batched
digest), oldest first, with a small gap between messages to stay under
Telegram's flood limit. A posting is recorded as "sent" the moment its message
goes out, so nothing is ever sent twice and an outage only retries what didn't
make it.

## Project layout

```
jobradar/
  config.py          keywords, telegram, sources, interval
  state.py           the SQLite database (jobradar.db): sent jobs, sources, history,
                     applications, conversations and messages
  classifier.py      recall-first "is this a job posting?"
  extraction.py      title / remote / salary / contact / apply-url
  filters.py         keyword + remote
  dedup.py           near-match duplicate detection
  pipeline.py        the whole run: collect → filter → dedup → send
  service.py         wiring + the serve loop
  cli.py             entry point
  collectors/        one class per source type (Tier A + Tier B)
  delivery/          digest formatting + Telegram sender
  resume/            résumés from your profile: profile rules, content (AI checks),
                     fonts (find + subset TrueType), pdf (writer), render (layout), builder
  apply/             auto-apply: contacts, engine (gates/caps/queue), senders,
                     conversations (mirror + reply), language (zh/en)
  web/               the dashboard: app.py (server + API), index.html, configfile.py
tests/               python -m unittest discover -s tests
```

## Notes

- Non-commercial use only (a condition of Reddit's free tier).
- Tier B scraping conflicts with some sites' terms; the accepted consequence is
  losing access to those sites, which degrades gracefully — Tier A keeps working.
- The `contact` field can be personal data; it's kept only in the posting text
  and never written to logs.
