"""X (Twitter): search links and account links under Sources, the token on
Job search, and only new posts read each check. No network."""

import json
import unittest
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

from jobradar.collectors.base import CollectorError, FetchContext
from jobradar.collectors.twitter import TwitterCollector
from jobradar.sites import describe, resolve

NOW = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)


class FakeHttp:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = answer, error, []

    def get(self, url, headers=None, **kw):
        self.calls.append((url, headers))
        if self.error:
            raise CollectorError(self.error)
        return 200, json.dumps(self.answer).encode()


class LinkTests(unittest.TestCase):
    def test_search_and_account_links(self):
        s = resolve(["https://x.com/search?q=%E6%8B%9B%E8%81%98%20%E8%BF%9C%E7%A8%8B%20web3&src=typed_query"])[0]
        self.assertEqual((s["type"], s["query"]), ("twitter", "招聘 远程 web3 -is:retweet"))
        self.assertEqual(s["name"], resolve(["x.com/search?q=招聘 远程 web3"])[0]["name"])   # stable
        self.assertEqual(resolve(["https://x.com/search?q=hiring%20golang&f=live"])[0]["name"], "x-hiring-golang")
        self.assertEqual(resolve(["https://twitter.com/remoteok"])[0]["query"], "from:remoteok -is:retweet")
        self.assertEqual(resolve(["x.com", "https://x.com/home"]), [{"name": "x", "type": "twitter", "tier": "A"}])
        self.assertEqual(describe("https://x.com/search?q=hiring%20golang")["detail"], "Searches: hiring golang -is:retweet")
        names = [x["name"] for x in resolve(["x.com/search?q=hiring golang", "x.com/search?q=招聘 远程"])]
        self.assertEqual(len(set(names)), 2)                          # several searches, several sources


class CollectorTests(unittest.TestCase):
    def collector(self, http, query="招聘 远程 -is:retweet"):
        return TwitterCollector(name="x-1", tier="A", http=http,
                                config={"query": query, "x_bearer_token": "BEARER"})

    def test_reads_only_new_posts(self):
        http = FakeHttp({"data": [{"id": "9", "text": "招聘远程 Go 开发 DM @hr_anna", "created_at": "2026-12-02T10:00:00Z"}]})
        items = list(self.collector(http).fetch(FetchContext(since=NOW - timedelta(hours=4), now=NOW, user_agent="t")))
        url, headers = http.calls[0]
        self.assertIn("query=%E6%8B%9B%E8%81%98%20%E8%BF%9C%E7%A8%8B%20-is%3Aretweet", url)
        self.assertIn("start_time=2026-12-02T08%3A00%3A00Z", url)
        self.assertEqual(headers["Authorization"], "Bearer BEARER")
        self.assertEqual(items[0].url, "https://twitter.com/i/web/status/9")
        http = FakeHttp({"data": []})                                  # the first check: at most 7 days back
        list(self.collector(http).fetch(FetchContext(since=NOW - timedelta(days=30), now=NOW, user_agent="t")))
        self.assertIn("start_time=2026-11-25T13%3A00%3A00Z", http.calls[0][0])

    def test_plain_errors(self):
        for code, words in (("HTTP 401", "refused the Bearer token"), ("HTTP 403", "doesn't include search"),
                            ("429 rate limited", "limit is reached")):
            with self.assertRaises(CollectorError) as cm:
                list(self.collector(FakeHttp(error=f"{code} for https://api.twitter.com/...")).fetch(
                    FetchContext(since=None, now=NOW, user_agent="t")))
            self.assertIn(words, str(cm.exception))
            self.assertNotIn("BEARER", str(cm.exception))


if __name__ == "__main__":
    unittest.main()


class QuotaTests(unittest.TestCase):
    def test_excludes_south_asia_and_reads_25_at_most(self):
        http = FakeHttp({"data": [{"id": "1", "text": "Students &amp; recent graduates", "created_at": "2026-12-02T10:00:00Z"}]})
        c = TwitterCollector(name="x", tier="A", http=http, config={"query": "hiring remote -is:retweet", "x_bearer_token": "B"})
        items = list(c.fetch(FetchContext(since=None, now=NOW, user_agent="t")))
        url = http.calls[0][0]
        self.assertIn("max_results=25", url)
        for word in ("-India", "-Pakistan", "-LPA", "-Bangalore"):
            self.assertIn(word, unquote(url))
        self.assertEqual(items[0].raw_text, "Students & recent graduates")     # no "&amp;"
