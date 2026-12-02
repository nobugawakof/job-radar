"""Message language (Chinese by default) and the few phrases Job Radar itself
writes in Telegram (auto-apply and reply notices) and in the generated résumé.

``message_language`` in the config:

* ``"zh"`` (default) — applications are written in Simplified Chinese;
* ``"en"`` — in English;
* ``"auto"`` — in the job post's own language.
"""

from __future__ import annotations

import re

LANGUAGES = ("zh", "en", "auto")
_CJK = re.compile(r"[一-鿿]")


def resolve(setting: str | None, text: str = "") -> str:
    """"zh" or "en" for one message, given the setting and the job post."""
    s = (setting or "zh").strip().lower()
    if s == "en":
        return "en"
    if s == "auto":
        cjk = len(_CJK.findall(text or ""))
        return "zh" if cjk >= 10 or (text and cjk / max(len(text), 1) > 0.05) else "en"
    return "zh"


def ui(setting: str | None) -> str:
    """Language for Job Radar's own notices: English only if chosen, else Chinese."""
    return "en" if (setting or "zh").strip().lower() == "en" else "zh"


PHRASES = {
    "dry_run": {"zh": "📝 <b>演练</b> — 将会投递（{fit}）", "en": "📝 <b>DRY RUN</b> — would apply ({fit})"},
    "handover": {"zh": "📨 <b>请手动投递</b>（{fit}）", "en": "📨 <b>Ready for you to send</b> ({fit})"},
    "handover_tg": {"zh": "① 点下方按钮，打开与 {contact} 的对话\n② 复制下面的消息并发送\n③ 再把随后发来的简历 PDF 转发给对方",
                    "en": "① Tap the button below to open a chat with {contact}\n② Copy the message below and send it\n"
                          "③ Then forward the résumé PDF that follows"},
    "handover_email": {"zh": "发邮件到 {contact}，主题：{subject}\n正文复制下面的消息，附上随后发来的简历 PDF。",
                       "en": "Email {contact}, subject: {subject}\nUse the message below as the text and attach "
                             "the résumé PDF that follows."},
    "open_chat": {"zh": "打开与 {contact} 的对话", "en": "Open chat with {contact}"},
    "forward_ok": {"zh": "收到 ✅ 下次检查时会处理这条职位（也可以在网页上点 Check now）。",
                   "en": "Got it ✅ This job is checked at the next run (or press Check now on the dashboard)."},
    "forward_link_ok": {"zh": "收到 ✅ 已打开链接：{title}\n下次检查时会处理这条职位。",
                        "en": "Got it ✅ Opened the link: {title}\nThis job is checked at the next run."},
    "forward_link_failed": {"zh": "打不开这个链接（{why}）。请转发或复制职位的文字内容。",
                            "en": "I couldn't read that link ({why}). Forward or paste the job's text instead."},
    "forward_link_only": {"zh": "只有链接我打不开（需要登录的网站）。请转发或复制职位的文字内容。",
                          "en": "I can't open that link (the site needs a login). Forward or paste the job's text instead."},
    "forward_unknown": {"zh": "这个对话还没有关联 Job Radar 账号。请先在网页的 My Telegram 里点 Link my bot chat。",
                        "en": "This chat isn't linked to a Job Radar account yet. Use Link my bot chat on My Telegram first."},
    "handover_file": {"zh": "📎 {title} 的简历", "en": "📎 Résumé for {title}"},
    "applied": {"zh": "✅ <b>已投递</b>，通过 {channel} {contact}（{fit}）",
                "en": "✅ <b>Applied</b> via {channel} {contact} ({fit})"},
    "to": {"zh": "发送给：{channel} {contact}", "en": "To: {channel} {contact}"},
    "why": {"zh": "理由：{reason}", "en": "Why: {reason}"},
    "subject": {"zh": "主题：{subject}", "en": "Subject: {subject}"},
    "fit": {"zh": "匹配度 {score}/100", "en": "fit {score}/100"},
    "template": {"zh": "模板", "en": "template"},
    "no_resume": {"zh": "⚠️ 未找到简历 PDF", "en": "⚠️ résumé PDF not found"},
    "reply": {"zh": "💬 <b>{who}</b> 回复了你{job}：\n{text}", "en": "💬 <b>{who}</b> replied{job}:\n{text}"},
    "reply_job": {"zh": "（{title}）", "en": " ({title})"},
    "channel_telegram": {"zh": "Telegram", "en": "Telegram"},
    "channel_email": {"zh": "邮件", "en": "Email"},
    "resume_tailored": {"zh": "📎 已为该职位定制简历：{file}", "en": "📎 Résumé tailored for this job: {file}"},
    "resume_failed": {"zh": "⚠️ 简历生成失败：{error}", "en": "⚠️ Couldn't make the résumé: {error}"},
    "skills_match": {"zh": "🔎 技能匹配 {matched}/{total}（{pct}%）", "en": "🔎 Skills matched {matched}/{total} ({pct}%)"},
    "skills_gap": {"zh": "缺少（不会写进简历）：{skills}", "en": "Missing (not put on the résumé): {skills}"},
    "resume_long": {"zh": "⚠️ 简历共 {pages} 页，超过 {limit} 页上限，可精简资料",
                    "en": "⚠️ The résumé is {pages} pages, over the {limit}-page limit; consider trimming your profile"},
    # The résumé itself (sent to recruiters)
    "link_ok": {"zh": "✅ 已连接到 Job Radar 账号 {name}。职位提醒和投递通知会发到这里。",
                "en": "✅ Linked to the Job Radar account {name}. Job alerts and notices will come here."},
    "link_bad": {"zh": "这个链接码无效或已过期。请在 Job Radar 网页上重新点“连接我的机器人聊天”。",
                 "en": "That link code is wrong or expired. Press \"Link my bot chat\" on the Job Radar page again."},
    "link_hello": {"zh": "你好！要接收职位提醒，请在 Job Radar 网页上点“连接我的机器人聊天”。",
                   "en": "Hi! To get job alerts, press \"Link my bot chat\" on the Job Radar page."},
    "cv_intro": {"zh": "职业概述", "en": "Professional Summary"},
    "cv_skills": {"zh": "技术技能", "en": "Technical Skills"},
    "cv_experience": {"zh": "工作经历", "en": "Work Experience"},
    "cv_projects": {"zh": "重点项目", "en": "Key Projects"},
    "cv_stack": {"zh": "技术栈：", "en": "Tech stack: "},
    "cv_role": {"zh": "角色：", "en": "Role: "},
    "cv_education": {"zh": "教育背景", "en": "Education"},
    "cv_languages": {"zh": "语言能力", "en": "Languages"},
    "cv_present": {"zh": "至今", "en": "Present"},
    "cv_male": {"zh": "男", "en": "Male"},
    "cv_female": {"zh": "女", "en": "Female"},
    "cv_born": {"zh": "出生：{date}", "en": "Born {date}"},
    "cv_file": {"zh": "{name}_简历", "en": "{name}_Resume"},
}


def t(key: str, lang: str, **values: str) -> str:
    return PHRASES[key][lang if lang in ("zh", "en") else "zh"].format(**values)
