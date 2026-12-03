"""The OpenAI-compatible AI provider (DeepSeek, Qwen…), for servers where the
Claude and Gemini APIs aren't offered. No network: ai._post_json is faked."""

import json
import unittest
from unittest import mock

from jobradar import ai
from jobradar.config import Config


def reply(obj, finish="stop"):
    return {"choices": [{"finish_reason": finish, "message": {"content": json.dumps(obj, ensure_ascii=False)}}]}


class OpenAiProviderTests(unittest.TestCase):
    def capture(self, answer):
        seen = {}

        def fake(url, body, headers, timeout):
            seen.update(url=url, body=body, headers=headers)
            return answer

        return seen, fake

    def test_enrich_through_deepseek_by_default(self):
        seen, fake = self.capture(reply({"is_hiring": True, "title": "Acme — Go dev", "matches_search": False,
                                         "mismatch_reason": "sales role"}))
        with mock.patch.object(ai, "_post_json", fake):
            r = ai.enrich("We're hiring", provider="openai", api_key="sk-1", criteria="- backend")
        self.assertEqual(seen["url"], "https://api.deepseek.com/chat/completions")
        self.assertEqual(seen["headers"]["Authorization"], "Bearer sk-1")
        self.assertEqual(seen["body"]["model"], "deepseek-chat")                 # the Claude default isn't sent
        self.assertEqual(seen["body"]["response_format"], {"type": "json_object"})
        self.assertIn("JSON", seen["body"]["messages"][0]["content"])
        self.assertIn("backend", seen["body"]["messages"][0]["content"])
        self.assertEqual((r.title, r.matches_search), ("Acme — Go dev", False))

    def test_other_servers_and_models(self):
        seen, fake = self.capture(reply({"is_hiring": True}))
        with mock.patch.object(ai, "_post_json", fake):
            ai.enrich("x hiring", provider="openai", api_key="k", model="qwen-plus",
                      base_url="https://dashscope-intl.aliyuncs.com/compatible-mode/v1/")
        self.assertEqual(seen["url"], "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions")
        self.assertEqual(seen["body"]["model"], "qwen-plus")
        with mock.patch.object(ai, "_post_json", fake):        # plain http is refused, the key isn't sent
            self.assertIsNone(ai.enrich("x", provider="openai", api_key="k", base_url="http://evil.example"))

    def test_draft_tailor_and_check(self):
        _, fake = self.capture(reply({"fit_score": 93, "fit_reason": "ok", "language": "zh", "message": "您好",
                                      "email_subject": "s", "email_body": "b"}))
        with mock.patch.object(ai, "_post_json", fake):
            d = ai.draft_application("招聘 Go", resume_text="Go, 5 years", provider="openai", api_key="k")
            self.assertEqual((d.fit_score, d.message), (93, "您好"))
            self.assertIsNone(ai.draft_application("x", resume_pdf=b"%PDF", provider="openai", api_key="k"))  # no PDFs
            ok, msg = ai.check(provider="openai", api_key="k")
        self.assertTrue(ok)
        self.assertIn("deepseek-chat", msg)
        _, fake = self.capture(reply({"job_title": "后端工程师", "experience": []}))
        with mock.patch.object(ai, "_post_json", fake):
            self.assertEqual(ai.tailor_resume({"name": "Mei", "job_title": "Backend"}, "post", provider="openai",
                                              api_key="k")["job_title"], "后端工程师")

    def test_a_refusal_is_no_answer(self):
        _, fake = self.capture(reply({}, finish="content_filter"))
        with mock.patch.object(ai, "_post_json", fake):
            self.assertIsNone(ai.enrich("x", provider="openai", api_key="k"))

    def test_key_for_each_provider(self):
        c = Config(anthropic_api_key="a", gemini_api_key="g", openai_api_key="o")
        self.assertEqual([ai.key_for(Config(**{**c.__dict__, "ai_provider": p})) for p in ("claude", "gemini", "openai")],
                         ["a", "g", "o"])

    def test_region_refusal_points_to_this_provider(self):
        self.assertIn("OpenAI-compatible", ai.explain("HTTP 403: Request not allowed"))


if __name__ == "__main__":
    unittest.main()
