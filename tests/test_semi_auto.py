"""Semi-auto: Job Radar prepares the application (fit check, tailored résumé,
message) and hands it to the user's bot chat with an "Open chat" button; the
user sends it. No Telegram login needed."""

import io
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from jobradar import accounts as acc
from jobradar import auth
from jobradar.ai import ApplicationDraft
from jobradar.apply.engine import Applier
from jobradar.config import Config
from jobradar.delivery.telegram import TelegramTransport
from jobradar.models import Posting
from jobradar.service import EveryoneApplier, Service
from jobradar.state import State, utcnow

NOW = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
PROFILE = {"name": "Mei Chen", "job_title": "Backend Engineer", "education": [{"school": "MIT"}]}


def posting(key, text):
    return Posting(title="Go Developer", description=text, source="tg", source_tier="A",
                   source_url=f"https://t.me/jobs/{key}", posted_at=NOW, collected_at=NOW,
                   content_hash=key, source_type="telegram")


class Sender:
    channel = "telegram"

    def __init__(self):
        self.sent = []

    def send(self, *a, **k):
        self.sent.append(a)

    def close(self):
        pass


class EngineTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.state = State(self.dir / "jobradar.db")
        self.pdf = self.dir / "Mei_Chen_Resume.pdf"
        self.pdf.write_bytes(b"%PDF-1.4")
        self.handed, self.sender = [], Sender()

    def applier(self, **cfg):
        builder = mock.Mock(build=mock.Mock(return_value=self.pdf), relative=mock.Mock(return_value="cv.pdf"))
        return Applier(Config(apply_mode="semi", apply_channels=["telegram", "email"], apply_delay_seconds=[0, 0],
                              message_language="en", **cfg), self.state, senders={"telegram": self.sender},
                       drafter=lambda e: ApplicationDraft(95, "strong match", "Hello, I'm applying.", "Application", "Hello"),
                       notify=lambda t: None, resume_builder=builder, ai_available=True,
                       handover=lambda text, pdf, markup: self.handed.append((text, pdf, markup)), sleep=lambda s: None)

    def test_hands_over_message_resume_and_button(self):
        r = self.applier().run([posting("fp1", "Hiring a Go dev. Contact @hr_anna")], NOW)
        self.assertEqual((r.handed_over, r.sent), (1, 0))
        self.assertEqual(self.sender.sent, [])                          # nothing sent from any account
        text, pdf, markup = self.handed[0]
        self.assertIn("Ready for you to send", text)
        self.assertIn("open a chat with @hr_anna", text)
        self.assertIn("<code>Hello, I'm applying.</code>", text)          # tap to copy in Telegram
        self.assertEqual(pdf, self.pdf)
        self.assertEqual(markup["inline_keyboard"][0][0]["url"], "https://t.me/hr_anna")
        self.assertEqual(self.state.get_application("fp1")["status"], "handed_over")
        # the same person isn't handed over again within the cooldown
        r = self.applier().run([posting("fp2", "Another role. Contact @hr_anna")], NOW)
        self.assertEqual((r.handed_over, r.skipped_cooldown), (0, 1))

    def test_email_only_jobs_are_handed_over_too(self):
        self.applier().run([posting("fp3", "Hiring a Go dev. Send your CV to jobs@acme.io")], NOW)
        text, pdf, markup = self.handed[0]
        self.assertIn("Email jobs@acme.io", text)
        self.assertIsNone(markup)

    def test_daily_cap_counts_handed_over(self):
        posts = [posting(f"fp{i}", f"Role {i}. Contact @hr_p{i}") for i in range(4)]
        r = self.applier(apply_daily_cap=2).run(posts, NOW)
        self.assertEqual((r.handed_over, r.waiting), (2, 2))

    def test_chinese_by_default(self):
        a = self.applier()
        a.config = Config(apply_mode="semi", apply_channels=["telegram"], apply_delay_seconds=[0, 0])
        a.run([posting("fp4", "招聘 Go 开发，联系 @hr_anna")], NOW)
        text, _, markup = self.handed[0]
        self.assertIn("请手动投递", text)
        self.assertEqual(markup["inline_keyboard"][0][0]["text"], "打开与 @hr_anna 的对话")


class FakeTransport:
    def __init__(self):
        self.messages, self.documents = [], []

    def send_message(self, chat, text, **kw):
        self.messages.append((str(chat), text, kw.get("reply_markup")))

    def send_document(self, chat, path, caption=""):
        self.documents.append((str(chat), Path(path).name))


class WhoGetsSemiAutoTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        (self.dir / "config.toml").write_text("", "utf-8")
        cfg = Config(telegram_bot_token="123:abc", telegram_chat_id="1000", apply_mode="auto", regions=[],
                     apply_delay_seconds=[0, 0], message_language="en", telegram_api_id="1", telegram_api_hash="h",
                     apply_keywords=["go"])
        self.svc = Service(cfg, config_path=str(self.dir / "config.toml"))
        self.svc.transport = FakeTransport()
        st = self.svc.state
        self.mei = st.user_create("mei", auth.hash_password("password123"))       # no Telegram login, bot chat linked
        st.user_update(self.mei, bot_chat_id="555")
        st.for_user(self.mei).set_profile(PROFILE)
        self.bo = st.user_create("bo", auth.hash_password("password123"))         # neither: nothing for him
        st.for_user(self.bo).set_profile({**PROFILE, "name": "Bo Li"})

    def test_auto_without_a_telegram_login_falls_back_to_semi_auto(self):
        from jobradar.resume import render

        pdf = self.dir / "cv.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        with mock.patch("jobradar.apply.engine.template_draft",
                        lambda *a, **k: ApplicationDraft(None, "t", "Hello", "Application", "Hello")), \
                mock.patch.object(render, "pick_font", lambda *a, **k: None), \
                mock.patch("jobradar.resume.builder.ResumeBuilder.build", return_value=pdf):
            appliers = list(EveryoneApplier(self.svc)._appliers())
            self.assertEqual([(u["username"], a.mode) for u, a in appliers], [("mei", "semi")])
            report = EveryoneApplier(self.svc).run([posting("fp1", "Go developer wanted. Contact @hr_anna")], utcnow())
        self.assertEqual(report.handed_over, 1)
        chat, text, markup = self.svc.transport.messages[-1]
        self.assertEqual(chat, "555")
        self.assertEqual(markup["inline_keyboard"][0][0]["url"], "https://t.me/hr_anna")
        self.assertEqual(self.svc.transport.documents, [("555", "cv.pdf")])
        self.assertEqual(self.svc.state.for_user(self.mei).get_application("fp1")["status"], "handed_over")

    def test_semi_needs_no_login_but_auto_users_with_one_send(self):
        user = self.svc.state.user_get(self.mei)
        sess = acc.session_file(acc.session_path(self.svc.config, self.svc.base_dir, user))
        sess.parent.mkdir(parents=True, exist_ok=True)
        sess.write_text("x")
        modes = {u["username"]: a.mode for u, a in EveryoneApplier(self.svc)._appliers()}
        self.assertEqual(modes, {"mei": "auto"})                        # linked → really sends
        self.svc.config = Config(**{**self.svc.config.__dict__, "apply_mode": "semi"})
        modes = {u["username"]: a.mode for u, a in EveryoneApplier(self.svc)._appliers()}
        self.assertEqual(modes, {"mei": "semi"})                        # semi for everyone with a bot chat


class SendDocumentTests(unittest.TestCase):
    def test_multipart_upload(self):
        seen = {}

        def fake_urlopen(req, timeout):
            seen.update(url=req.full_url, ctype=req.headers["Content-type"], body=req.data)
            return io.BytesIO(json.dumps({"ok": True, "result": {"message_id": 9}}).encode())

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "Mei_Chen_Resume.pdf"
            p.write_bytes(b"%PDF-1.4 data")
            with mock.patch("urllib.request.urlopen", fake_urlopen):
                r = TelegramTransport("123:abc").send_document("555", p, caption="cv")
        self.assertEqual(r["message_id"], 9)
        self.assertTrue(seen["url"].endswith("/sendDocument"))
        self.assertTrue(seen["ctype"].startswith("multipart/form-data; boundary="))
        self.assertIn(b'filename="Mei_Chen_Resume.pdf"', seen["body"])
        self.assertIn(b"%PDF-1.4 data", seen["body"])
        self.assertIn(b'name="chat_id"\r\n\r\n555', seen["body"])


if __name__ == "__main__":
    unittest.main()
