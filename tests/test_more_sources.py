"""Ways in for jobs on login-walled platforms: forwarding a job to the bot,
job-alert emails over IMAP, and Douban groups / Tieba pages. No network."""

import email
import email.policy
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from unittest import mock

from jobradar import auth
from jobradar.collectors import imap as imapmod
from jobradar.collectors.base import FetchContext
from jobradar.collectors.forwarded import CHANNEL, ForwardedCollector
from jobradar.collectors.listing import post_links
from jobradar.config import Config, build_sources
from jobradar.delivery.inbox import BotInbox
from jobradar.service import Service
from jobradar.sites import describe, resolve
from jobradar.state import utcnow

NOW = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
JOB_TEXT = "【远程】招聘 Go 后端工程师，全职远程，月薪 30-40K，USDT 结算。有意者联系 TG @hr_anna"


# ------------------------------------------------------------- forward to the bot
class ForwardTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        (self.dir / "config.toml").write_text("", "utf-8")
        self.svc = Service(Config(telegram_bot_token="123:abc", telegram_chat_id="1000", message_language="en"),
                           config_path=str(self.dir / "config.toml"))
        self.uid = self.svc.state.user_create("mei", auth.hash_password("password123"))
        self.svc.state.user_update(self.uid, bot_chat_id="555")

    def msg(self, text, n=7):
        return {"message_id": n, "text": text, "chat": {"id": 555, "type": "private"}}

    def test_a_linked_user_forwards_a_job(self):
        reply = self.svc._forwarded({"id": 555, "type": "private"}, self.msg(JOB_TEXT))
        self.assertIn("checked at the next run", reply)
        posts = self.svc.state.bot_posts(CHANNEL)
        self.assertEqual([p["text"] for p in posts], [JOB_TEXT])
        items = list(ForwardedCollector(name="forwarded", tier="A", config={}, http=None).fetch(
            FetchContext(since=utcnow() - timedelta(hours=1), now=utcnow(), user_agent="t",
                         bot_posts=self.svc.state.bot_posts)))
        self.assertEqual([(i.raw_text, i.external_id) for i in items], [(JOB_TEXT, "fwd/555/7")])

    def test_the_admin_can_forward_too_strangers_cannot(self):
        self.assertIn("checked", self.svc._forwarded({"id": 1000}, self.msg(JOB_TEXT, 8)))
        self.assertIn("isn't linked", self.svc._forwarded({"id": 999}, self.msg(JOB_TEXT, 9)))
        self.assertEqual(len(self.svc.state.bot_posts(CHANNEL)), 1)

    def test_a_bare_link_asks_for_the_text(self):
        reply = self.svc._forwarded({"id": 555}, self.msg("https://www.zhipin.com/job_detail/abc.html"))
        self.assertIn("Forward or paste the job's text", reply)
        self.assertEqual(self.svc.state.bot_posts(CHANNEL), [])

    def test_the_inbox_routes_private_messages(self):
        box = BotInbox("123:abc", self.svc.state)
        got = []
        box.on_private(lambda chat, m: got.append(m["text"]) or None)
        box._file({"update_id": 1, "message": self.msg(JOB_TEXT)})
        box._file({"update_id": 2, "message": {**self.msg("/help"), "text": "/help"}})          # commands aren't jobs
        box._file({"update_id": 3, "message": {**self.msg(JOB_TEXT), "chat": {"id": -5, "type": "group"}}})
        self.assertEqual(got, [JOB_TEXT])

    def test_the_source_is_always_there_with_a_bot(self):
        names = [s["name"] for s in build_sources(Config(telegram_bot_token="1:x"), None)]
        self.assertIn("forwarded", names)
        self.assertIn("hackernews", names)                   # the built-in defaults still apply


WECHAT_ARTICLE = """<html><head><title>远程招聘 | 某某科技</title><script>var a=1;</script></head><body>
<div id="js_article"><h1 class="rich_media_title" id="activity-name">【远程】招聘 Go 后端工程师（可全球远程）</h1>
<div class="rich_media_meta_list">某某科技 2026-12-01</div>
<div class="rich_media_content" id="js_content" style="visibility: hidden;">
<p>岗位：Go 后端工程师，全职远程。</p><p>要求：3 年以上 Go 经验，熟悉 Kubernetes。</p>
<p>薪资：月薪 35-45K，可 USDT 结算。简历投递：TG @hr_anna</p></div></div>
<div class="qr_code_pc">微信扫一扫关注该公众号</div></body></html>"""
WECHAT_CHECK = """<html><head><title>微信公众平台</title></head><body><div class="weui-msg">
<h2>环境异常</h2><p>当前环境异常，完成验证后即可继续访问。</p><a>去验证</a></div></body></html>"""


class FakeHttp:
    def __init__(self, page):
        self.page, self.asked = page, []

    def get(self, url, **kw):
        self.asked.append(url)
        return 200, self.page.encode()


class ForwardedLinkTests(unittest.TestCase):
    def test_a_public_wechat_article_is_read(self):
        from jobradar.collectors.listing import read_link

        title, text = read_link("https://mp.weixin.qq.com/s/AbCdEf", "JobRadar/1", FakeHttp(WECHAT_ARTICLE))
        self.assertEqual(title, "【远程】招聘 Go 后端工程师（可全球远程）")
        self.assertIn("月薪 35-45K", text)
        self.assertIn("@hr_anna", text)
        self.assertNotIn("var a=1", text)

    def test_what_is_refused(self):
        from jobradar.collectors.listing import LinkError, read_link

        http = FakeHttp(WECHAT_CHECK)
        with self.assertRaisesRegex(LinkError, "bot check"):
            read_link("https://mp.weixin.qq.com/s/AbCdEf", "JobRadar/1", http)       # WeChat's 环境异常 page
        for url in ("https://weibo.com/123/abc", "https://www.xiaohongshu.com/explore/1", "https://v.douyin.com/x/",
                    "https://www.zhipin.com/job_detail/1.html", "https://user.qzone.qq.com/1"):
            http = FakeHttp(WECHAT_ARTICLE)
            with self.assertRaisesRegex(LinkError, "needs a login"):
                read_link(url, "JobRadar/1", http)
            self.assertEqual(http.asked, [], url)                                      # not even fetched
        with self.assertRaisesRegex(LinkError, "https"):
            read_link("http://example.com/job", "JobRadar/1", FakeHttp(WECHAT_ARTICLE))

    def test_the_bot_reads_a_forwarded_link(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        (Path(d.name) / "config.toml").write_text("", "utf-8")
        svc = Service(Config(telegram_bot_token="123:abc", telegram_chat_id="1000", message_language="en"),
                      config_path=str(Path(d.name) / "config.toml"))
        msg = {"message_id": 3, "text": "https://mp.weixin.qq.com/s/AbCdEf", "chat": {"id": 1000, "type": "private"}}
        with mock.patch("jobradar.collectors.listing.HttpClient", lambda *a, **k: FakeHttp(WECHAT_ARTICLE)):
            reply = svc._forwarded({"id": 1000}, msg)
        self.assertIn("Opened the link: 【远程】招聘 Go 后端工程师", reply)
        stored = svc.state.bot_posts(CHANNEL)[0]["text"]
        self.assertIn("月薪 35-45K", stored)
        self.assertIn("https://mp.weixin.qq.com/s/AbCdEf", stored)
        with mock.patch("jobradar.collectors.listing.HttpClient", lambda *a, **k: FakeHttp(WECHAT_CHECK)):
            reply = svc._forwarded({"id": 1000}, {**msg, "message_id": 4})
        self.assertIn("couldn't read that link (the page answered with a bot check)", reply)
        self.assertEqual(len(svc.state.bot_posts(CHANNEL)), 1)


# ------------------------------------------------------------- job-alert emails
def alert_email(html=True):
    m = EmailMessage()
    m["Subject"] = "3 new jobs for 'backend remote'"
    m["From"] = "jobalerts-noreply@linkedin.com"
    m["Date"] = email.utils.format_datetime(NOW - timedelta(hours=2))
    m["Message-ID"] = "<abc@linkedin.com>"
    plain = ("Your job alert for backend remote\n\n"
             "Senior Go Engineer\nAcme Web3\nRemote (Worldwide)\nhttps://www.linkedin.com/comm/jobs/view/111/?trk=a\n\n"
             "Backend Developer (Python)\nBetaPay · Singapore (Remote)\nhttps://www.linkedin.com/comm/jobs/view/222/\n\n"
             "Unsubscribe: https://www.linkedin.com/comm/psettings/email-unsubscribe?x=1\n")
    m.set_content(plain)
    if html:
        m.add_alternative(
            "<html><head><style>p{}</style></head><body>"
            "<p><a href='https://www.linkedin.com/comm/jobs/view/111/?trk=a'>Senior Go Engineer</a></p><p>Acme Web3 · Remote</p>"
            "<p><a href='https://www.linkedin.com/comm/jobs/view/222/'>Backend Developer (Python)</a></p><p>BetaPay · Singapore</p>"
            "<p><a href='https://www.linkedin.com/comm/psettings/email-unsubscribe?x=1'>Unsubscribe</a></p></body></html>",
            subtype="html")
    return m.as_bytes()


class FakeImap:
    def __init__(self, *a, **k):
        self.selected = None

    def login(self, user, pw):
        if pw != "app-pass":
            raise imapmod.imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")

    def select(self, folder, readonly=False):
        self.selected = (folder, readonly)
        return "OK", [b"1"]

    def search(self, charset, *crit):
        return "OK", [b"1"]

    def fetch(self, num, what):
        assert "PEEK" in what                                 # never marks the email read
        return "OK", [(b"1 (BODY[] {n}", alert_email())]

    def logout(self):
        pass


class ImapTests(unittest.TestCase):
    def collector(self, pw="app-pass"):
        return imapmod.ImapCollector(name="email-alerts", tier="A", http=None, config={
            "imap_host": "imap.example.com", "imap_user": "me@example.com", "imap_password": pw})

    def test_one_item_per_job_link(self):
        with mock.patch.object(imapmod.imaplib, "IMAP4_SSL", FakeImap):
            items = list(self.collector().fetch(FetchContext(since=None, now=NOW, user_agent="t")))
        self.assertEqual([i.url for i in items], ["https://www.linkedin.com/comm/jobs/view/111/?trk=a",
                                                   "https://www.linkedin.com/comm/jobs/view/222/"])
        self.assertIn("Senior Go Engineer", items[0].raw_text)
        self.assertIn("Remote (Worldwide)", items[0].raw_text)
        self.assertIn("BetaPay", items[1].raw_text)
        self.assertNotIn("Unsubscribe", " ".join(i.raw_text for i in items))
        self.assertEqual(len({i.external_id for i in items}), 2)

    def test_html_only_emails(self):
        m = email.message_from_bytes(alert_email(), policy=email.policy.default)
        m2 = EmailMessage()
        m2.set_content(m.get_body(("html",)).get_content(), subtype="html")
        jobs = imapmod.split_jobs(imapmod.email_text(m2))
        self.assertEqual([j[1] for j in jobs], ["https://www.linkedin.com/comm/jobs/view/111/?trk=a",
                                                "https://www.linkedin.com/comm/jobs/view/222/"])

    def test_wrong_password_is_a_clear_error_without_the_password(self):
        with mock.patch.object(imapmod.imaplib, "IMAP4_SSL", FakeImap), self.assertRaises(Exception) as cm:
            list(self.collector("nope").fetch(FetchContext(since=None, now=NOW, user_agent="t")))
        self.assertIn("couldn't log in", str(cm.exception))
        self.assertNotIn("nope", str(cm.exception))

    def test_it_is_a_source_once_set(self):
        names = [s["name"] for s in build_sources(Config(imap_host="imap.example.com", imap_user="me@x.io"), None)]
        self.assertIn("email-alerts", names)
        self.assertNotIn("email-alerts", [s["name"] for s in build_sources(Config(), None)])


# ------------------------------------------------------------- Douban groups / Tieba
TIEBA_PAGE = """<html><body><div id="pagelet_frs-list"><code><!--
<ul id="thread_list"><li><a href="/p/8765432101" class="j_th_tit">招聘远程 Go 开发</a></li>
<li><a href="/p/8765432102" class="j_th_tit">远程前端，薪资面议</a></li><li><a href="/home/main?id=1">某用户</a></li></ul>
--></code></div></body></html>"""

DOUBAN_PAGE = """<html><body><table class="olt">
<tr><td><a href="https://www.douban.com/group/topic/301/" title="远程工作：招 Go 后端">远程工作：招 Go 后端</a></td></tr>
<tr><td><a href="https://www.douban.com/group/topic/302/">数字游民 前端开发</a></td></tr>
<tr><td><a href="https://www.douban.com/people/someone/">someone</a></td></tr>
</table></body></html>"""


class DoubanTiebaTests(unittest.TestCase):
    def test_links(self):
        d = resolve(["https://www.douban.com/group/567865/"])[0]
        self.assertEqual((d["type"], d["url"], d["tier"]), ("listing", "https://www.douban.com/group/567865/discussion", "B"))
        t = resolve(["https://tieba.baidu.com/f?kw=远程工作"])[0]
        self.assertEqual((t["type"], t["url"]), ("listing", "https://tieba.baidu.com/f?kw=%E8%BF%9C%E7%A8%8B%E5%B7%A5%E4%BD%9C"))
        self.assertEqual(t["name"], resolve(["tieba.baidu.com/f?kw=%E8%BF%9C%E7%A8%8B%E5%B7%A5%E4%BD%9C"])[0]["name"])
        self.assertEqual(describe("https://www.douban.com/group/567865/")["kind"], "豆瓣小组 Douban group")
        self.assertEqual(describe("https://tieba.baidu.com/f?kw=web3")["kind"], "百度贴吧 Tieba")
        for bad in ("https://movie.douban.com/subject/1/", "https://www.douban.com/group/topic/301/", "tieba.baidu.com"):
            self.assertFalse(describe(bad)["ok"], bad)

    def test_post_links_including_ones_hidden_in_comments(self):
        t = resolve(["https://tieba.baidu.com/f?kw=web3"])[0]
        self.assertEqual(post_links(TIEBA_PAGE, t["url"], t["link_pattern"]),
                         ["https://tieba.baidu.com/p/8765432101", "https://tieba.baidu.com/p/8765432102"])
        d = resolve(["https://www.douban.com/group/567865/"])[0]
        self.assertEqual(post_links(DOUBAN_PAGE, d["url"], d["link_pattern"]),
                         ["https://www.douban.com/group/topic/301/", "https://www.douban.com/group/topic/302/"])


if __name__ == "__main__":
    unittest.main()
