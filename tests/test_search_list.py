"""The Job search tab's "Where to search" list: any pasted link is described
(what it will be read as, or why it can't be), and the list is one setting."""

import json
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from threading import Thread

from jobradar.sites import describe, resolve
from jobradar.web import app as web


class DescribeTests(unittest.TestCase):
    def test_kinds(self):
        cases = {
            "https://t.me/webjobs_Ari": ("Telegram channel", ["tg-webjobs_ari"], "telegram_login"),
            "@remote_jobs": ("Telegram channel", ["tg-remote_jobs"], "telegram_login"),
            "https://v2ex.com/go/jobs": ("V2EX", ["v2ex-jobs"], ""),
            "v2ex.com": ("V2EX", ["v2ex-jobs", "v2ex-remote"], ""),
            "https://www.reddit.com/r/forhire": ("Reddit", ["reddit-forhire"], ""),
            "news.ycombinator.com": ("Hacker News", ["hackernews"], ""),
            "https://remoteok.com/remote-dev-jobs.rss": ("Feed", ["remoteok-com"], ""),
            "https://example.com/careers": ("Web page", ["example-com"], ""),
        }
        for link, (kind, names, needs) in cases.items():
            with self.subTest(link=link):
                d = describe(link)
                self.assertTrue(d["ok"])
                self.assertEqual((d["kind"], d["names"], d["needs"]), (kind, names, needs))
                self.assertEqual([s["name"] for s in resolve([link])], names)   # the same as a check reads

    def test_unreadable_links_say_why(self):
        for link, why in (("https://www.zhipin.com/web/geek/job", "BOSS直聘"),
                          ("https://t.me/+AbCdEf123", "invite links"),
                          ("hello", "Not a link")):
            with self.subTest(link=link):
                d = describe(link)
                self.assertFalse(d["ok"])
                self.assertIn(why, d["detail"])
                self.assertEqual(d["names"], [])

    def test_describing_logs_nothing(self):
        with self.assertNoLogs("jobradar", "WARNING"):
            describe("https://t.me/+AbCdEf123")
            describe("https://www.linkedin.com/jobs")


class DashboardTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        cfg = Path(d.name) / "config.toml"
        cfg.write_text('en = ["news.ycombinator.com"]\ncn = ["v2ex.com/go/jobs"]\n', "utf-8")
        self.server = web.make_server(cfg, port=0)
        Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.server.server_address[1]}{path}",
                                   data=json.dumps(body).encode() if body is not None else None, method=method,
                                   headers={"Cookie": f"{web.COOKIE}={self.server.token}",
                                            "X-Requested-With": "jobradar", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_state_lists_both_old_lists_as_one(self):
        st = self.call("GET", "/api/state")[1]
        self.assertEqual([x["kind"] for x in st["search_list"]], ["Hacker News", "V2EX"])
        self.assertNotIn("known_sites", st)
        self.assertTrue(all(s["names"] for s in st["suggested_sites"]))

    def test_describe_endpoint(self):
        status, body = self.call("POST", "/api/sources/describe",
                                 {"links": ["https://t.me/webjobs_Ari", " ", "https://www.zhipin.com/x"]})
        self.assertEqual(status, 200)
        self.assertEqual([(x["kind"], x["ok"]) for x in body["links"]],
                         [("Telegram channel", True), ("Can't be read", False)])
        self.assertEqual(self.call("POST", "/api/sources/describe", {"links": "x"})[0], 400)

    def test_saving_the_list(self):
        status, st = self.call("POST", "/api/config", {"changes": {"en": ["https://t.me/webjobs_Ari", "v2ex.com"],
                                                                   "cn": []}})
        self.assertEqual(status, 200, st)
        self.assertEqual([x["input"] for x in st["search_list"]], ["https://t.me/webjobs_Ari", "v2ex.com"])
        self.assertIn("tg-webjobs_ari", [s["name"] for s in st["sources"]])


if __name__ == "__main__":
    unittest.main()
