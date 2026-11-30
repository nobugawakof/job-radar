"""Auto-apply only applies to near-perfect matches, judged honestly:
- the AI scores fit from the user's profile as entered, never from the résumé
  tailored for that job (the tailored résumé is made only after the job passes);
- a job below the bar gets no résumé and no application;
- the bar is 90 and can't be set lower."""

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from jobradar import ai
from jobradar.ai import ApplicationDraft
from jobradar.apply.engine import Applier, build_applier
from jobradar.apply.senders import SendResult
from jobradar.config import MIN_FIT_SCORE, Config, load
from jobradar.models import Posting
from jobradar.state import State
from jobradar.web import configfile as cf

NOW = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
PROFILE = {"name": "Mei Chen", "job_title": "Backend Engineer", "skills": "Go, PostgreSQL",
           "education": [{"school": "MIT"}]}


def posting(key="fp1"):
    return Posting(title="Go Developer", description="We're hiring a Go developer. Contact @hr_anna",
                   source="tg", source_tier="A", source_url="https://t.me/jobs/1", posted_at=NOW,
                   collected_at=NOW, content_hash=key, source_type="telegram")


class Sender:
    channel = "telegram"

    def __init__(self):
        self.sent = []

    def send(self, contact, *, message, subject, attachment):
        self.sent.append(contact)
        return SendResult(peer_id="1", display_name="HR", text_id="7", file_id="8")

    def close(self):
        pass


class FitBarTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.state = State(self.dir / "jobradar.db")

    def run_with_score(self, score):
        builder = mock.Mock()
        builder.build.return_value = self.dir / "cv.pdf"
        builder.relative.return_value = "cv.pdf"
        (self.dir / "cv.pdf").write_bytes(b"%PDF-1.4")
        sender = Sender()
        app = Applier(Config(apply_mode="auto", apply_delay_seconds=[0, 0], message_language="en"), self.state,
                      senders={"telegram": sender},
                      drafter=lambda e: ApplicationDraft(score, "r", "Hello", "Application", "Hello"),
                      notify=lambda t: None, resume_builder=builder, ai_available=True, sleep=lambda s: None)
        return app.run([posting()], NOW), builder, sender

    def test_below_the_bar_gets_no_resume_and_no_application(self):
        report, builder, sender = self.run_with_score(89)
        self.assertEqual((report.sent, report.skipped_fit), (0, 1))
        builder.build.assert_not_called()             # no résumé is made for a job that didn't pass
        self.assertEqual(sender.sent, [])

    def test_at_the_bar_applies(self):
        report, builder, sender = self.run_with_score(90)
        self.assertEqual(report.sent, 1)
        builder.build.assert_called_once()
        self.assertEqual(sender.sent, ["@hr_anna"])

    def test_the_score_is_judged_from_the_profile_as_entered(self):
        self.state.set_profile(PROFILE)
        cfg = Config(apply_mode="dry_run", use_ai=True, anthropic_api_key="k", message_language="en")
        seen = []

        def fake(url, body, headers, timeout):
            seen.append(body)
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(
                {"fit_score": 60, "fit_reason": "no Kubernetes", "language": "en", "message": "Hi",
                 "email_subject": "s", "email_body": "b"})}]}

        app = build_applier(cfg, self.state, base_dir=self.dir, notify=lambda t: None)
        with mock.patch.object(ai, "_post_json", fake), \
                mock.patch("jobradar.resume.builder.ResumeBuilder.build") as build:
            report = app.run([posting()], NOW)
        self.assertEqual(report.skipped_fit, 1)
        build.assert_not_called()
        self.assertEqual(len(seen), 1)                                  # one call: the fit check
        sent_text = json.dumps(seen[0]["messages"], ensure_ascii=False)
        self.assertIn("Job title: Backend Engineer", sent_text)          # the profile's own facts
        self.assertIn("NOT been tailored", seen[0]["system"])
        self.assertIn("90+ only when", seen[0]["system"])

    def test_the_bar_cant_go_below_90(self):
        self.assertEqual((MIN_FIT_SCORE, Config().apply_min_score), (90, 90))
        p = self.dir / "config.toml"
        for written, used in ((70, 90), (85, 90), (95, 95)):
            p.write_text(f"apply_min_score = {written}\n", "utf-8")
            self.assertEqual(load(p).apply_min_score, used)
        with self.assertRaises(cf.ConfigError):
            cf.coerce("apply_min_score", 50)


if __name__ == "__main__":
    unittest.main()
