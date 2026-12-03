"""Sources without a feed (电鸭 Eleduck, 程序员客栈, 码市) read from their list
page, and PTT boards read from their Atom feed. Canned pages, no network."""

import unittest
from datetime import datetime, timezone

from jobradar.collectors.base import CollectorError, FetchContext, SourceBlocked
from jobradar.collectors.listing import ListingCollector, post_links, read_post
from jobradar.collectors.rss import RssCollector
from jobradar.sites import describe, resolve

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)

LIST_PAGE = """<html><head><title>电鸭社区</title></head><body>
<nav><a href="/">首页</a><a href="/categories/5">招聘</a><a href="/login">登录</a></nav>
<ul>
  <li><a href="/posts/Abc123">【远程】招聘 Go 后端工程师</a></li>
  <li><a href="https://eleduck.com/posts/Def456?from=list#top">【远程】前端开发</a></li>
  <li><a href="/posts/Abc123">（重复链接）</a></li>
  <li><a href="https://other.example.com/posts/zzz999">外站</a></li>
  <li><a href="/posts/Gone99">已删除</a></li>
</ul></body></html>"""

POST_1 = """<html><head><title>【远程】招聘 Go 后端工程师 - 电鸭社区</title>
<script>var x = "不要读我";</script><style>.a{}</style></head><body>
<header>电鸭 导航 登录</header>
<article><h1>【远程】招聘 Go 后端工程师</h1>
<p>我们是一家 Web3 公司，招聘 Go 后端工程师，全职远程。</p>
<p>要求：三年以上 Go 经验，熟悉 PostgreSQL。</p><p>薪资：月薪 30-40K，USDT 结算。联系 TG @hr_anna</p></article>
<footer>© 电鸭</footer></body></html>"""

POST_2 = """<html><head><title>【远程】前端开发 | 电鸭社区</title></head><body>
<main><h1>【远程】前端开发</h1><div>React / TypeScript，远程，薪资面议，简历发 jobs@acme.io。这里是一段足够长的职位描述文字。</div></main>
</body></html>"""

ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Soft_Job</title>
<entry><title>[徵才] 遠端 Golang 後端工程師</title>
<link href="https://www.ptt.cc/bbs/Soft_Job/M.1764000000.A.123.html"/>
<id>https://www.ptt.cc/bbs/Soft_Job/M.1764000000.A.123.html</id>
<published>2026-12-01T08:00:00+08:00</published>
<content type="html">公司：Acme&lt;br&gt;工作地點：台北 / 可全遠端&lt;br&gt;薪資：月薪 9-12 萬</content></entry>
</feed>""".encode()


class FakeHttp:
    """Like HttpClient: unknown URLs fail with a CollectorError (a 404)."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def get(self, url, **kw):
        self.asked.append(url)
        if url not in self.pages:
            raise CollectorError(f"HTTP 404 for {url}")
        body = self.pages[url]
        return 200, body.encode() if isinstance(body, str) else body


def ctx():
    return FetchContext(since=None, now=NOW, user_agent="JobRadar/1")


def collector(pages, url="https://eleduck.com/"):
    return ListingCollector(name="eleduck", tier="B", config={"url": url}, http=FakeHttp(pages))


class ListingTests(unittest.TestCase):
    def test_post_links_same_site_unique_in_order(self):
        links = post_links(LIST_PAGE, "https://eleduck.com/", r"/posts/[A-Za-z0-9]+$")
        self.assertEqual(links, ["https://eleduck.com/posts/Abc123", "https://eleduck.com/posts/Def456?from=list",
                                 "https://eleduck.com/posts/Gone99"])

    def test_the_default_pattern_finds_post_pages_not_menus(self):
        from jobradar.collectors.listing import DEFAULT_LINK_PATTERN
        links = post_links(LIST_PAGE, "https://eleduck.com/", DEFAULT_LINK_PATTERN)
        self.assertNotIn("https://eleduck.com/categories/5", links)
        self.assertIn("https://eleduck.com/posts/Abc123", links)

    def test_reads_each_post_without_page_noise(self):
        title, text = read_post(POST_1)
        self.assertEqual(title, "【远程】招聘 Go 后端工程师")
        self.assertIn("月薪 30-40K", text)
        self.assertIn("@hr_anna", text)
        for noise in ("不要读我", "导航", "© 电鸭"):
            self.assertNotIn(noise, text)

    def test_fetch(self):
        pages = {"https://eleduck.com/": LIST_PAGE, "https://eleduck.com/posts/Abc123": POST_1,
                 "https://eleduck.com/posts/Def456?from=list": POST_2}     # Gone99 is a 404: skipped
        c = collector(pages)
        items = list(c.fetch(ctx()))
        self.assertEqual([i.url for i in items], ["https://eleduck.com/posts/Abc123",
                                                   "https://eleduck.com/posts/Def456?from=list"])
        self.assertEqual(items[0].title_hint, "【远程】招聘 Go 后端工程师")
        self.assertIn("全职远程", items[0].raw_text)
        self.assertEqual(items[1].title_hint, "【远程】前端开发")
        self.assertEqual(len({i.external_id for i in items}), 2)
        self.assertEqual(c.http.asked.count("https://eleduck.com/robots.txt"), 1)   # read once

    def test_robots_txt_is_respected(self):
        pages = {"https://eleduck.com/robots.txt": "User-agent: *\nDisallow: /\n", "https://eleduck.com/": LIST_PAGE}
        with self.assertRaises(SourceBlocked):
            list(collector(pages).fetch(ctx()))
        pages = {"https://eleduck.com/robots.txt": "User-agent: *\nDisallow: /posts/Abc123\n",
                 "https://eleduck.com/": LIST_PAGE, "https://eleduck.com/posts/Abc123": POST_1,
                 "https://eleduck.com/posts/Def456?from=list": POST_2}
        self.assertEqual([i.url for i in collector(pages).fetch(ctx())], ["https://eleduck.com/posts/Def456?from=list"])

    def test_a_page_built_by_javascript_says_so(self):
        pages = {"https://codemart.com/projects": '<html><body><div id="app"></div><script src="/app.js"></script></body></html>'}
        with self.assertRaises(CollectorError) as cm:
            list(collector(pages, "https://codemart.com/projects").fetch(ctx()))
        self.assertIn("JavaScript", str(cm.exception))


CHALLENGE = """<html><head><title>电鸭社区-专注远程工作招聘交流-远程工作，从电鸭开始</title></head><body>
<div>验证码加载中...</div><button>点击验证</button>
<footer>电鸭是国内最早的远程工作社区。© 2019-2026 eleduck.com 版权所有 电鸭陕ICP备2025065785号-1</footer></body></html>"""


class BotCheckTests(unittest.TestCase):
    def test_a_bot_check_page_is_never_passed_on_as_a_job(self):
        from jobradar.collectors.listing import is_challenge

        self.assertTrue(is_challenge(CHALLENGE))
        self.assertFalse(is_challenge(POST_1))
        pages = {"https://eleduck.com/": LIST_PAGE, "https://eleduck.com/posts/Abc123": CHALLENGE,
                 "https://eleduck.com/posts/Def456?from=list": POST_2}
        self.assertEqual([i.url for i in collector(pages).fetch(ctx())], ["https://eleduck.com/posts/Def456?from=list"])
        pages["https://eleduck.com/posts/Def456?from=list"] = CHALLENGE
        with self.assertRaises(CollectorError) as cm:
            list(collector(pages).fetch(ctx()))
        self.assertIn("bot check", str(cm.exception))

    def test_a_bot_check_instead_of_the_list(self):
        with self.assertRaises(CollectorError) as cm:
            list(collector({"https://eleduck.com/": CHALLENGE}).fetch(ctx()))
        self.assertIn("bot check (CAPTCHA)", str(cm.exception))


class PttTests(unittest.TestCase):
    def test_board_feed(self):
        items = list(RssCollector.parse(ATOM, "ptt-soft_job"))
        self.assertEqual(items[0].title_hint, "[徵才] 遠端 Golang 後端工程師")
        self.assertIn("可全遠端", items[0].raw_text)
        self.assertEqual(items[0].url, "https://www.ptt.cc/bbs/Soft_Job/M.1764000000.A.123.html")
        self.assertIsNotNone(items[0].posted_at)


class SiteLinkTests(unittest.TestCase):
    def test_links(self):
        cases = {
            "https://www.ptt.cc/bbs/Soft_Job/index.html": ("PTT", "rss", "https://www.ptt.cc/atom/Soft_Job.xml"),
            "ptt.cc/bbs/Tech_Job": ("PTT", "rss", "https://www.ptt.cc/atom/Tech_Job.xml"),
            "eleduck.com": ("电鸭 Eleduck", "listing", "https://eleduck.com/"),
            "https://eleduck.com/categories/5": ("电鸭 Eleduck", "listing", "https://eleduck.com/categories/5"),
            "https://www.proginn.com": ("程序员客栈 Proginn", "listing", "https://www.proginn.com/"),
            "codemart.com": ("码市 Codemart", "listing", "https://codemart.com/projects"),
        }
        for link, (kind, typ, url) in cases.items():
            with self.subTest(link=link):
                self.assertEqual(describe(link)["kind"], kind)
                src = resolve([link])[0]
                self.assertEqual((src["type"], src["url"]), (typ, url))
                self.assertEqual(src["tier"], "B" if typ == "listing" else "A")


if __name__ == "__main__":
    unittest.main()
