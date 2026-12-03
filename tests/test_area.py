"""The owner's fixed hiring area: Greater China + Southeast Asia, or remote
worldwide. Chinese posts count as local; unclear English posts go to Review."""

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from jobradar.config import DEFAULT_REGIONS, Config, load
from jobradar.extraction import extract
from jobradar.filters import REJECT, Settings, evaluate, is_chinese
from jobradar.models import Posting
from jobradar.state import utcnow


def posting(text, title="Backend engineer"):
    ext = extract(text, given_title=title)          # as a check does before filtering
    return Posting(title=title, description=text, source="s", source_tier="A", source_url="",
                   posted_at=utcnow() - timedelta(hours=1), collected_at=utcnow(), location=ext.location,
                   is_remote=ext.is_remote, is_worldwide=ext.is_worldwide)


def decide(text):
    r = evaluate(posting(text), Settings(keywords=[], remote_only=False, regions=list(DEFAULT_REGIONS),
                                         unknown_location="review", chinese_local=True))
    if r.decision == REJECT:
        return "drop"
    return "review" if r.reason == "review" else "send"


CASES = [
    # English: only the area or worldwide; unclear → Review; elsewhere → dropped
    ("We're hiring a backend engineer. Remote (Worldwide).", "send"),
    ("Backend engineer. Location: Singapore. Python, Go.", "send"),
    ("Backend engineer, Hong Kong office, hybrid.", "send"),
    ("Backend engineer in Kuala Lumpur, Malaysia.", "send"),
    ("Backend engineer, Shanghai, China.", "send"),
    ("Senior backend engineer. Remote, US only.", "drop"),
    ("Backend engineer. Location: Berlin, Germany.", "drop"),
    ("We're hiring a backend engineer to build our APIs. Apply at jobs@acme.io", "review"),
    # The two X posts the owner was sent: India, given away by a small city, a flag or the pay
    ("HIRING: Backend Developer (Python) @ FreJun\n₹5–9 LPA\nFully Remote\n1–3 yrs experience\nDM to apply", "drop"),
    ("HIRING: Full Stack Developer Intern\nJiifto\nBhopal, Madhya Pradesh 🇮🇳\nRemote | Full-time Internship", "drop"),
    ("Remote backend engineer, salary PKR 300k, apply by DM", "drop"),
    ("Remote Go engineer 🇸🇬 team, apply by DM", "send"),
    # Chinese: kept, unless one clearly names somewhere else (then Review)
    ("招聘后端工程师，负责核心服务开发，要求三年以上 Go 经验，远程办公。", "send"),
    ("【上海】招聘后端开发工程师，熟悉 Python 和 MySQL，薪资面议。", "send"),
    ("招聘后端工程师，工作地点：美国旧金山，需要能到岗办公，薪资优厚。", "review"),
]


class AreaTests(unittest.TestCase):
    def test_cases(self):
        for text, want in CASES:
            with self.subTest(text=text):
                self.assertEqual(decide(text), want)

    def test_chinese_or_not(self):
        self.assertTrue(is_chinese("招聘后端工程师，负责核心服务开发，远程办公。"))
        self.assertFalse(is_chinese("Backend engineer at 字节跳动 (ByteDance). Remote worldwide, Go and Kubernetes."))
        self.assertFalse(is_chinese(""))

    def test_defaults_and_old_configs(self):
        c = Config()
        self.assertEqual((c.regions, c.unknown_location, c.chinese_posts_local),
                         (list(DEFAULT_REGIONS), "review", True))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.toml"
            p.write_text("regions = []\n", "utf-8")                 # saved by an older dashboard
            self.assertEqual(load(p).regions, list(DEFAULT_REGIONS))
            p.write_text('regions = ["Japan"]\n', "utf-8")          # set by hand: kept
            self.assertEqual(load(p).regions, ["Japan"])


if __name__ == "__main__":
    unittest.main()
