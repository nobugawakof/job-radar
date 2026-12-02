"""A job must say how to apply; posts without a contact, link or messenger ID
are dropped before Review, the AI check and alerts (owner's rule)."""

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from jobradar.apply.contacts import has_way_to_apply
from jobradar.collectors.base import FetchContext
from jobradar.config import Config
from jobradar.models import Posting
from jobradar.service import Service
from jobradar.state import utcnow

SCREENSHOT = ("Hiring: Senior Backend Engineer (Go) | Remote\n\nWe're looking for an experienced Senior Backend "
              "Engineer with strong expertise in Golang and Node.js to design, develop, and scale a secure "
              "multi-tenant fintech platform supporting digital payments and financial services.\n\n🔷 5+")
X_POST = "https://twitter.com/i/web/status/2127"


class RuleTests(unittest.TestCase):
    def test_no_way_to_apply(self):
        self.assertFalse(has_way_to_apply(SCREENSHOT, source_url=X_POST))
        self.assertFalse(has_way_to_apply("We're hiring a Go dev, DM me!", source_url=X_POST))
        self.assertFalse(has_way_to_apply("招聘 Go 后端，远程，私聊", source_url="https://t.me/jobs_cn/55"))
        self.assertFalse(has_way_to_apply("Hiring Go dev, see https://t.me/jobs_cn/55", source_url="https://t.me/jobs_cn/56"))
        self.assertFalse(has_way_to_apply("Hiring Go dev, contact @jobs_cn", source_url="https://t.me/jobs_cn/56"))  # the channel itself
        self.assertFalse(has_way_to_apply("Hiring Go dev, ask @jobradar_bot", source_url="https://t.me/x/1"))       # a bot

    def test_ways_to_apply(self):
        for text in ("Hiring Go dev. DM @hr_anna", "Hiring Go dev, CV to jobs@acme.io",
                     "Hiring Go dev, apply: https://acme.io/careers/123", "Hiring Go dev https://t.co/AbC123",
                     "招聘 Go 后端，微信：hr_anna2024", "招聘 Go 后端，VX hr-anna-88", "招聘前端 QQ 123456789",
                     "Remote role, WhatsApp +60123456789", "招聘，联系 t.me/hr_anna"):
            with self.subTest(text=text):
                self.assertTrue(has_way_to_apply(text, source_url=X_POST))
        # a job-board page is where you apply
        self.assertTrue(has_way_to_apply("Senior Go Engineer at Acme", source_url="https://weworkremotely.com/remote-jobs/acme-go"))
        self.assertTrue(has_way_to_apply("Go Engineer", source_url="https://www.linkedin.com/comm/jobs/view/111/"))
        self.assertFalse(has_way_to_apply("Go Engineer", source_url=None))          # forwarded text with nothing


class PipelineTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        (Path(d.name) / "config.toml").write_text("", "utf-8")
        self.svc = Service(Config(keywords=[], regions=[], telegram_chat_id="1", message_interval_seconds=0),
                           config_path=str(Path(d.name) / "config.toml"))

    def test_dropped_before_review_and_counted(self):
        from jobradar.models import RawItem

        items = [RawItem(source="x-1", external_id="1", raw_text=SCREENSHOT, url=X_POST, posted_at=utcnow()),
                 RawItem(source="x-1", external_id="2", raw_text="We're hiring a remote Go developer. DM @hr_anna to apply",
                         url="https://twitter.com/i/web/status/2128", posted_at=utcnow())]
        p = self.svc.pipeline
        p.source_defs = [{"name": "x-1", "type": "twitter", "tier": "A"}]
        p.transport = mock.Mock()
        with mock.patch.object(p, "_collect", side_effect=lambda sdef, now, summary: items):
            s = p.run()
        d = s.to_dict()
        self.assertEqual(d["rejected"]["no contact"], 1)
        self.assertEqual(d["delivered"], 1)
        self.assertEqual(self.svc.state.review_pending(), [])

    def test_items_already_in_review_are_cleared(self):
        p = self.svc.pipeline
        post = Posting(title="Senior Backend Engineer", description=SCREENSHOT, source="x-1", source_tier="A",
                       source_url=X_POST, posted_at=utcnow(), collected_at=utcnow())
        from jobradar.models import posting_to_dict
        self.svc.state.review_add("fp-old", posting_to_dict(post))
        p.source_defs = []
        p.run()
        self.assertEqual(self.svc.state.review_pending(), [])


class XQueryTests(unittest.TestCase):
    def test_only_posts_with_a_link_or_mention_are_read(self):
        from urllib.parse import unquote

        from jobradar.collectors.twitter import TwitterCollector

        class Http:
            url = None

            def get(self, url, headers=None, **kw):
                Http.url = url
                return 200, b'{"data": []}'

        c = TwitterCollector(name="x", tier="A", http=Http(), config={"query": "hiring remote -is:retweet",
                                                                       "x_bearer_token": "B"})
        list(c.fetch(FetchContext(since=utcnow() - timedelta(hours=1), now=utcnow(), user_agent="t")))
        self.assertIn("(has:links OR has:mentions)", unquote(Http.url))


if __name__ == "__main__":
    unittest.main()
