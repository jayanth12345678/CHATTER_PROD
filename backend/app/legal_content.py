"""Seed content for the legal pages.

The database, not this file, is what the app serves. This module is the initial
publication. To change a policy in production, publish a new version with
`python -m scripts.publish_legal --file <file.json>`; users are then prompted to
re-accept before they can start another conversation.
"""

from __future__ import annotations

from typing import Any

EFFECTIVE_AT = "2026-12-11T00:00:00+00:00"

LEGAL_CONTENT: list[dict[str, Any]] = [
    {
        "slug": "terms",
        "title": "Terms of Use",
        "summary": (
            "Chatter is an 18+ anonymous chat service. Use it kindly, keep it human, "
            "and understand that anonymity has limits."
        ),
        "version": "1.1.0",
        "requires_consent": True,
        "effective_at": EFFECTIVE_AT,
        "highlights": [
            {
                "icon": "calendar",
                "title": "You must be 18 or older",
                "body": "Chatter is only for adults. If you are under 18, please do not use it.",
            },
            {
                "icon": "heart",
                "title": "Treat people like people",
                "body": "No hate, bullying, harassment, threats or discrimination. Ever.",
            },
            {
                "icon": "shield",
                "title": "Respect boundaries",
                "body": "Either person can end a chat at any time. No means no on the first ask.",
            },
        ],
        "sections": [
            {
                "heading": "1. Agreement",
                "paragraphs": [
                    "These terms are an agreement between you and Chatter. By creating a "
                    "session you confirm that you are 18 or older, that you have read the "
                    "current terms, privacy policy and community guidelines, and that you "
                    "accept them.",
                    "We version every policy. If a version changes, the app asks you to "
                    "review and accept the new one before you can join the queue again.",
                ],
            },
            {
                "heading": "2. What Chatter is",
                "paragraphs": [
                    "Chatter is a free, anonymous, one-to-one text chat. You choose a "
                    "temporary display name; no email, phone number, photo or social account "
                    "is required. We do not verify identity and we do not provide profiles, "
                    "followers or a searchable history.",
                    "Matching is random. We cannot promise that you will meet someone, that "
                    "a conversation will be enjoyable, or that another person is who they "
                    "claim to be. Use the same caution you would with any stranger.",
                    "After a conversation, you may leave a private vibe note: whether you "
                    "would talk again and up to two positive stamps. The other person never "
                    "sees a rejection, and no public score, star rating or percentage is "
                    "shown. A mutual 'would' creates a Spark; keeping a Spark is private, and "
                    "a connection appears only when both people keep it. Connections can be "
                    "rung when both people are online, and a shared streak counts a day only "
                    "when both people sent a message that day.",
                    "You may also invite the other person to a short game of Connect 4 inside "
                    "the chat. Games are optional, unranked and never affect a rating or a "
                    "connection.",
                ],
            },
            {
                "heading": "3. Acceptable use",
                "paragraphs": [
                    "Your use of Chatter is governed by our Community Guidelines, which are "
                    "part of these terms. In short:",
                ],
                "bullets": [
                    "No harassment, hate speech, threats or discriminatory abuse.",
                    "No sexual content, sexual requests or any content involving minors.",
                    "No sharing of another person's private information without consent.",
                    "No spam, scams, phishing, malware, advertising or impersonation.",
                    "No illegal activity and no attempts to break, overload or probe the service.",
                ],
            },
            {
                "heading": "4. Moderation and reports",
                "paragraphs": [
                    "You can report a conversation and optionally block the other person. "
                    "A report ends the chat immediately. Reports are stored for human review "
                    "with a snapshot of recent messages so review still works after the "
                    "conversation is deleted, and may lead to a session being blocked from "
                    "the service. The other person is not told who reported them or what "
                    "happened.",
                    "You can also report or block a saved connection from the lobby, even "
                    "when no chat is open. A report freezes the link; a block removes it and "
                    "prevents future pairing.",
                    "We do not read every message. We are not a monitoring service, a crisis "
                    "service or an emergency service. If someone is in immediate danger, "
                    "contact local emergency services.",
                ],
            },
            {
                "heading": "5. Anonymity has limits",
                "paragraphs": [
                    "Anonymous does not mean untraceable. We keep a small amount of session "
                    "and safety data, described in the Privacy Policy. We may preserve or "
                    "disclose information when the law requires it, when someone's safety is "
                    "at risk, or to investigate serious abuse.",
                ],
            },
            {
                "heading": "6. Availability and changes",
                "paragraphs": [
                    "Chatter is provided as-is. The service may change, pause or stop at any "
                    "time. We do not guarantee uptime, message delivery or that a match will "
                    "be resumed after a connection loss.",
                    "We may update these terms. Continued use after an update requires "
                    "accepting the new version in the app.",
                ],
            },
            {
                "heading": "7. Ending your access",
                "paragraphs": [
                    "You can end your session at any time from the app. We may restrict or "
                    "end access if we believe these terms or the Community Guidelines were "
                    "broken, or to protect the service and its users.",
                ],
            },
            {
                "heading": "8. Disclaimers",
                "paragraphs": [
                    "To the fullest extent allowed by law, Chatter is not responsible for "
                    "the content of conversations, for another user's conduct, or for "
                    "indirect or consequential loss arising from use of the service. Nothing "
                    "in these terms excludes rights that cannot legally be excluded.",
                ],
            },
            {
                "heading": "9. Contact",
                "paragraphs": [
                    "Questions about these terms: safety@chatter.example. Replace this "
                    "placeholder with the operator's real contact address before deploying.",
                ],
            },
        ],
    },
    {
        "slug": "privacy",
        "title": "Privacy Policy",
        "summary": (
            "A small amount of data keeps Chatter working and safe. No accounts, no ad "
            "trackers, no sale of personal data."
        ),
        "version": "1.1.0",
        "requires_consent": True,
        "effective_at": EFFECTIVE_AT,
        "highlights": [
            {
                "icon": "lock",
                "title": "No account, no real name",
                "body": "You are a display name and a random cookie. No email or phone number is required.",
            },
            {
                "icon": "eye",
                "title": "No ad trackers",
                "body": "No third-party analytics, advertising pixels or social embeds. Fonts are served locally.",
            },
            {
                "icon": "message",
                "title": "Messages are temporary",
                "body": "Chat messages are deleted with the match 30 days after it ends.",
            },
        ],
        "sections": [
            {
                "heading": "1. The short version",
                "paragraphs": [
                    "We collect the minimum needed to run a real-time anonymous chat: a "
                    "random session cookie, your chosen display name, an age confirmation, "
                    "your policy acceptances, match metadata, message bodies while they are "
                    "needed, and safety reports.",
                    "We do not require an email address, phone number, photo or real name. "
                    "We do not sell personal data. We do not run third-party advertising or "
                    "analytics on this app.",
                ],
            },
            {
                "heading": "2. What we store",
                "bullets": [
                    "Session: a random token in an HttpOnly cookie, and only its SHA-256 hash in PostgreSQL; your display name; the time you confirmed 18+; and expiry/end times.",
                    "Consent: which version of each policy you accepted and when. This is an immutable legal record.",
                    "Conversations: match start/end, reasons, and message text needed to deliver and briefly resume conversations.",
                    "Safety: reports, the category and optional note, whether you blocked the other person, a snapshot of the most recent messages at report time, and review status.",
                    "Vibe and connection data: your private post-chat verdict, the positive stamps you chose, Spark keeps, saved connections, the shared streak day markers, and your own stamps.",
                    "Games: the Connect 4 board, whose turn it is, move counts and the result. A game is deleted with its conversation.",
                    "Transient technical data: a hashed, short-lived rate-limit key derived from your IP address in Redis; online/queue presence; a socket ownership key; and, when Turnstile is enabled, a one-time bot-check token that is verified and not stored. This is not stored in the database.",
                ],
            },
            {
                "heading": "3. What we do not store",
                "bullets": [
                    "No email addresses, phone numbers, passwords or social logins.",
                    "No address book, contacts, precise location or advertising identifiers.",
                    "No raw IP addresses in PostgreSQL.",
                    "No message content in application logs.",
                    "No third-party cookies or browser fingerprinting.",
                ],
            },
            {
                "heading": "4. Why we keep it",
                "paragraphs": [
                    "Session data keeps you connected and lets a conversation survive a "
                    "refresh. Consent records prove what you agreed to. Message history lets "
                    "you resume after a dropped connection. Reports exist so a human can "
                    "review abuse. Vibe notes and stamps are aggregated privately for the "
                    "person who received them. Sparks and connections are the mutual next "
                    "step after a chat. Rate-limit and presence keys keep the service usable.",
                ],
            },
            {
                "heading": "5. Retention",
                "bullets": [
                    "Messages and match metadata: deleted 30 days after the match ends. Active matches are kept while they are active. Connect 4 boards are deleted with their match.",
                    "Reports: kept up to 180 days for safety review, including the evidence snapshot and moderation audit.",
                    "Vibe ratings and positive stamps: kept while the anonymous session exists, then deleted with the session retention window. Spark offers expire after 7 days; saved connections end when either anonymous session is deleted.",
                    "Ended or expired sessions and their consent rows: deleted 30 days after the session ends or expires.",
                    "Redis keys: queue and presence entries expire in seconds or minutes; rate-limit counters expire with their window.",
                ],
                "paragraphs": [
                    "A scheduled retention job enforces these periods. Until it runs, "
                    "deleted data may exist briefly in database backups.",
                ],
            },
            {
                "heading": "6. Cookies",
                "paragraphs": [
                    "Chatter sets one first-party cookie, `chatter_session`, so the server "
                    "can recognise your anonymous session. It is HttpOnly, SameSite=Lax, and "
                    "Secure on HTTPS deployments. There are no advertising or analytics "
                    "cookies. Clearing the cookie ends your ability to resume the session.",
                ],
            },
            {
                "heading": "7. Who sees what",
                "paragraphs": [
                    "Your conversation partner sees your display name and the messages you "
                    "send, and the game moves you make while a board is open. Moderators may "
                    "see a report, its evidence snapshot and the context needed to review it. "
                    "Private vibe verdicts are never shown to the person being rated. Positive "
                    "stamps are shown only in aggregate to the person who received them. There "
                    "are no public scores, stars, percentages or rejection notices. We do not "
                    "publish conversations and we do not sell personal data.",
                ],
            },
            {
                "heading": "8. Security",
                "paragraphs": [
                    "Sessions are cookie-only and tokens are stored hashed. WebSocket origins "
                    "are checked, frames are size-limited, messages are rate-limited, and "
                    "database/REST access is not exposed directly to the browser. Session "
                    "creation can be protected by a Cloudflare Turnstile human check. No system "
                    "is perfect; please avoid sharing identifying details in any anonymous chat.",
                ],
            },
            {
                "heading": "9. Your choices",
                "bullets": [
                    "End your session at any time from the app; the active match ends for both people.",
                    "Clear your browser cookie to remove your ability to resume.",
                    "Report and block a person from inside the chat.",
                    "Contact safety@chatter.example to ask about deletion or exercise applicable privacy rights. We may need enough information to locate the anonymous session.",
                ],
            },
            {
                "heading": "10. Children",
                "paragraphs": [
                    "Chatter is for adults 18 and over. We do not knowingly provide it to "
                    "children. If we learn that a session belongs to someone under 18, we will "
                    "end it and may remove related data.",
                ],
            },
            {
                "heading": "11. Changes",
                "paragraphs": [
                    "We version this policy. A new version is published in the database and "
                    "shown in the app; you must accept it before joining another queue. The "
                    "date and version of every acceptance are stored in your consent record.",
                ],
            },
        ],
    },
    {
        "slug": "guidelines",
        "title": "Community Guidelines",
        "summary": (
            "The rules that make a chat with a stranger feel safe. Kind, consensual, "
            "legal, and no personal information."
        ),
        "version": "1.1.0",
        "requires_consent": True,
        "effective_at": EFFECTIVE_AT,
        "highlights": [
            {
                "icon": "users",
                "title": "Consent is required",
                "body": "Stop when someone says stop. Either person can end the chat without explanation.",
            },
            {
                "icon": "ban",
                "title": "Zero tolerance",
                "body": "Hate, threats, sexual content and scams lead to an immediate end and review.",
            },
            {
                "icon": "sparkles",
                "title": "Leave it better",
                "body": "Be curious, not cruel. A little warmth goes a long way with a stranger.",
            },
        ],
        "sections": [
            {
                "heading": "1. Be a decent human",
                "paragraphs": [
                    "There is a real person behind the display name. Disagree without "
                    "attacking, ask before teasing, and accept a boundary the first time it "
                    "is stated. Silence is also an answer.",
                ],
            },
            {
                "heading": "2. Never acceptable",
                "bullets": [
                    "Hate speech, slurs, discrimination, threats or encouragement of harm.",
                    "Harassment, bullying, sexual pressure, stalking or repeated unwanted contact.",
                    "Sexual content or sexual requests. Everyone here is an adult; keep the space non-sexual.",
                    "Anything involving minors or exploitation.",
                    "Sharing someone else's private information, photos, address or workplace.",
                    "Spam, scams, phishing, malware, advertising or impersonation of Chatter staff.",
                    "Illegal activity or attempts to attack the service.",
                ],
            },
            {
                "heading": "3. Keep your identity yours",
                "paragraphs": [
                    "Do not share your full name, address, workplace, school schedule, bank "
                    "details or other identifying information. Do not ask for someone else's. "
                    "Do not move the conversation to another app just because a stranger asks. "
                    "The chat has everything needed for a good conversation.",
                ],
            },
            {
                "heading": "4. Endings are normal",
                "paragraphs": [
                    "A conversation does not owe you a conclusion. If the other person ends "
                    "it, let it end. Do not try to re-create the match to continue unwanted "
                    "contact. Use the queue to meet someone new instead.",
                ],
            },
            {
                "heading": "5. Report, don't retaliate",
                "paragraphs": [
                    "If something feels wrong, end the chat and report it. Add a short note "
                    "if it helps a reviewer. Block the person so the matcher avoids pairing "
                    "you again. Reports are for safety, not for winning an argument.",
                ],
            },
            {
                "heading": "6. What happens after a report",
                "paragraphs": [
                    "The conversation ends immediately. The report is queued for human review "
                    "with the category and note you provided. Depending on what happened, we "
                    "may block a session from the service. We cannot share the outcome because "
                    "sessions are anonymous.",
                ],
            },
            {
                "heading": "7. Private feedback, Sparks and games",
                "paragraphs": [
                    "After a chat you may leave a private vibe note. It is feedback for the "
                    "service, not a message to the other person: they never see a rejection or "
                    "a negative label. Only positive stamps are ever shown, and only to the "
                    "person who received them.",
                    "If you both choose to talk again, a Spark appears. Keep it only if you "
                    "mean it; keeps are private, and a connection appears only when both people "
                    "keep it. You can remove a connection at any time without notifying the "
                    "other person.",
                    "Connect 4 is optional and unranked. Invite once, accept or decline without "
                    "pressure, and do not use the board to harass someone. Either person can "
                    "leave the game or the chat at any moment.",
                ],
            },
            {
                "heading": "8. If you are struggling",
                "paragraphs": [
                    "Anonymous chat can be a light place, but it is not a substitute for "
                    "professional support. If you are in crisis, contact local emergency "
                    "services or a trusted health professional. Please do not use Chatter to "
                    "put someone else at risk.",
                ],
            },
        ],
    },
    {
        "slug": "safety",
        "title": "Safety Guide",
        "summary": (
            "Practical habits for talking to strangers: protect your identity, watch for "
            "red flags, and leave whenever you want."
        ),
        "version": "1.1.0",
        "requires_consent": False,
        "effective_at": EFFECTIVE_AT,
        "highlights": [
            {
                "icon": "shield",
                "title": "You hold the exit",
                "body": "End any chat instantly. You never owe a stranger an explanation.",
            },
            {
                "icon": "lock",
                "title": "Stay anonymous",
                "body": "No full names, no addresses, no money, no moving to another app.",
            },
            {
                "icon": "flag",
                "title": "Report early",
                "body": "One uncomfortable moment is enough. End, report, block, move on.",
            },
        ],
        "sections": [
            {
                "heading": "Before you start",
                "bullets": [
                    "Use a display name that does not identify you.",
                    "Do not share your full name, photos, workplace, school schedule, address, social handles, email or phone number.",
                    "Do not send money, gift cards or crypto, and do not click links a stranger sends.",
                    "Remember that anyone can claim anything. Kindness is not verification.",
                ],
            },
            {
                "heading": "Red flags",
                "bullets": [
                    "Asks you to move to another app immediately.",
                    "Asks for money, gift cards, crypto or 'verification' photos.",
                    "Claims to be in trouble and needs you to act urgently.",
                    "Sends sexual content or keeps pushing after a boundary.",
                    "Asks for identifying details 'just to be friendly'.",
                    "Makes you feel afraid, small or obligated to stay.",
                ],
                "paragraphs": [
                    "None of these require a debate. End the chat and report.",
                ],
            },
            {
                "heading": "If someone makes you uncomfortable",
                "paragraphs": [
                    "Use End chat. It ends the conversation for both people and gives you a "
                    "fresh start. Open the report dialog if you want a human to review what "
                    "happened. Choose block so the matcher avoids pairing you with them again.",
                ],
            },
            {
                "heading": "Sextortion and scams",
                "paragraphs": [
                    "Never send intimate images to someone you met anonymously. If someone "
                    "threatens to share images or information, stop responding, do not pay, "
                    "save what you can, and report the conversation. Contact local authorities "
                    "if the threat is serious. A report on Chatter is not a police report.",
                ],
            },
            {
                "heading": "Connections and games",
                "paragraphs": [
                    "A saved connection is still a stranger. Ring only when both of you are "
                    "online, and use the report or block action in the lobby if the link stops "
                    "feeling safe. Removing a connection is silent and does not notify the "
                    "other person.",
                    "A game is a small extra, not a reason to stay in an uncomfortable chat. "
                    "Decline an invite if you do not want to play, and leave the board if the "
                    "conversation turns. The same report and block actions remain available.",
                ],
            },
            {
                "heading": "If you are in danger",
                "paragraphs": [
                    "Chatter is not monitored 24/7 and cannot dispatch help. If you or "
                    "someone else is in immediate danger, contact your local emergency number "
                    "or a trusted person nearby. If you are thinking about harming yourself, "
                    "please reach out to a local crisis line or health professional.",
                ],
            },
            {
                "heading": "Protecting your account and device",
                "bullets": [
                    "Use a private or shared device carefully; sessions are stored in the browser cookie.",
                    "Log out on a shared device so the next person cannot resume your session.",
                    "Keep your browser and operating system updated.",
                    "Do not install anything a stranger asks you to install.",
                ],
            },
        ],
    },
]
