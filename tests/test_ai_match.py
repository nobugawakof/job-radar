"""The AI's final check: each job about to be sent must match the owner's
search, and the salary floor setting is monthly."""

import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from jobradar import ai
from jobradar.config import Config, load
from jobradar.models import Posting
from jobradar.service import Service
from jobradar.state import utcnow


def claude_reply(**fields):
    obj = {"is_hiring": True, "title": "Acme — Sales Lead", "company": "Acme", "role": "Sales Lead",
           "location": "", "is_remote": "remote", "is_worldwide": True, "salary": "",
           "responsibilities": [], "requirements": [], "apply": "", **fields}
    return {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(obj)}]}


class EnrichTests(unittest.TestCase):
    def test_search_goes_into_the_prompt_and_a_mismatch_comes_back(self):
        seen = {}

        def fake(url, body, headers, timeout):
            seen.update(body=body)
            return claude_reply(matches_search=False, mismatch_reason="A sales role, not engineering.")

        with mock.patch.object(ai, "_post_json", fake):
            r = ai.enrich("We need a sales lead. Our product is an AI backend.", api_key="k",
                          criteria="- Roles or fields they want: backend")
        self.assertFalse(r.matches_search)
        self.assertEqual(r.mismatch_reason, "A sales role, not engineering.")
        self.assertIn("Roles or fields they want: backend", seen["body"]["system"])
        self.assertIn("untrusted", seen["body"]["system"])
        self.assertIn("matches_search", seen["body"]["output_config"]["format"]["schema"]["required"])

    def test_missing_field_or_no_search_keeps_the_job(self):
        with mock.patch.object(ai, "_post_json", lambda *a: claude_reply()):
            self.assertTrue(ai.enrich("Hiring a Go developer", api_key="k", criteria="- x").matches_search)
        seen = {}

        def fake(url, body, headers, timeout):
            seen.update(body=body)
            return claude_reply()

        with mock.patch.object(ai, "_post_json", fake):
            ai.enrich("Hiring a Go developer", api_key="k")
        self.assertIn("No search is given", seen["body"]["system"])

    def test_gemini_gets_the_search_too(self):
        seen = {}

        def fake(url, body, headers, timeout):
            seen.update(body=body)
            text = json.dumps({"is_hiring": True, "matches_search": False, "mismatch_reason": "on-site"})
            return {"candidates": [{"content": {"parts": [{"text": text}]}}]}

        with mock.patch.object(ai, "_post_json", fake):
            r = ai.enrich("Hiring on-site", provider="gemini", api_key="k", model="gemini-2.5-flash",
                          criteria="- Remote jobs only (not on-site, not hybrid).")
        self.assertFalse(r.matches_search)
        self.assertIn("Remote jobs only", json.dumps(seen["body"], ensure_ascii=False))


class PipelineTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        (Path(d.name) / "config.toml").write_text("", "utf-8")
        cfg = Config(use_ai=True, anthropic_api_key="k", keywords=["backend", "golang"],
                     exclude_keywords=["sales"], remote_only=True, regions=["Malaysia"],
                     min_salary_usd_month=3000, ai_match_description="Backend developer, remote")
        self.svc = Service(cfg, config_path=str(Path(d.name) / "config.toml"))
        self.p = Posting(title="Sales lead", description="We need a sales lead for our backend product",
                         source="s", source_tier="A", source_url="", posted_at=utcnow() - timedelta(hours=1),
                         collected_at=utcnow())

    def test_criteria_from_the_settings(self):
        c = self.svc.pipeline._search_criteria()
        for part in ("In their words: Backend developer, remote", "backend, golang", "Never send jobs that are about: sales",
                     "Remote jobs only", "Malaysia", "3000 US dollars a month"):
            self.assertIn(part, c)

    def test_a_mismatch_is_dropped_a_match_is_kept(self):
        with mock.patch.object(ai, "_post_json", lambda *a: claude_reply(matches_search=False, mismatch_reason="sales")), \
                self.assertLogs("jobradar", "INFO") as logs:
            self.assertFalse(self.svc.pipeline._enrich(self.p))
        self.assertTrue(any("AI check: dropped" in m and "sales" in m for m in logs.output))
        with mock.patch.object(ai, "_post_json", lambda *a: claude_reply(matches_search=True)):
            self.assertTrue(self.svc.pipeline._enrich(self.p))
        with mock.patch.object(ai, "_post_json", side_effect=OSError("down")):
            self.assertTrue(self.svc.pipeline._enrich(self.p))      # AI down: the rules decide


class AiUnavailableTests(unittest.TestCase):
    def test_a_refused_region_keeps_jobs_and_explains_why(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        (Path(d.name) / "config.toml").write_text("", "utf-8")
        p = Service(Config(use_ai=True, anthropic_api_key="k", regions=[], keywords=[]),
                    config_path=str(Path(d.name) / "config.toml")).pipeline

        def refused(*a):
            raise ai._HttpError(403, '{"error": {"type": "forbidden", "message": "Request not allowed"}}')

        post = Posting(title="Go dev", description="We're hiring a remote Go developer. DM @hr_anna", source="s",
                       source_tier="A", source_url="https://x/1", posted_at=utcnow(), collected_at=utcnow())
        ai.last_error = ""
        with mock.patch.object(ai, "_post_json", refused):
            self.assertTrue(p._enrich(post))                 # kept: the filters decide
        self.assertIn("Request not allowed", ai.last_error)
        self.assertNotIn("\n", ai.last_error)               # one log line, not a JSON dump
        self.assertIn("this server's location", ai.explain(ai.last_error))
        self.assertIn("AI key was refused", ai.explain("HTTP 401: invalid x-api-key"))


class SalarySettingTests(unittest.TestCase):
    def test_old_yearly_floor_becomes_monthly(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.toml"
            p.write_text("min_salary_usd = 60000\n", "utf-8")
            self.assertEqual(load(p).min_salary_usd_month, 5000)
            p.write_text("min_salary_usd = 60000\nmin_salary_usd_month = 4000\n", "utf-8")
            self.assertEqual(load(p).min_salary_usd_month, 4000)

    def test_saving_the_monthly_floor_retires_the_yearly_one(self):
        from jobradar.web.configfile import apply_changes

        out = apply_changes({"min_salary_usd": 60000}, {"min_salary_usd_month": 4000})
        self.assertEqual(out, {"min_salary_usd_month": 4000})


if __name__ == "__main__":
    unittest.main()
