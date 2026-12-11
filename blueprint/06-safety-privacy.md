# 06 — Safety, privacy, and trust

An anonymous chat app that connects strangers is a **high-risk product**. The safety system is not
a feature; it is the product's license to exist. This document is the threat model, the controls,
and the operating rules.

**Non-negotiable:** Chatter is 18+. No minors. No exceptions. If a minor is discovered, the
account is permanently banned, content is removed, and the incident is escalated according to law.

---

## 1. Threat model

| # | Threat | Who is harmed | Likelihood | Impact | Primary controls |
|---|---|---|---|---|---|
| T1 | Minor accesses the app | Minors, everyone | High | Severe | 18+ gate, age estimation, device bans, reporting |
| T2 | Sexual harassment / unsolicited sexting | Mostly women | High | Severe | Text-first, consent tiers, filters, report, safe lane |
| T3 | Sextortion / romance scam | Lonely users | High | Severe | Scam shield, warnings, link/contact redaction, education |
| T4 | Grooming | Young adults | Medium | Severe | 18+ gate, behavior detection, report, human review |
| T5 | Doxxing / exact location | Women, activists | Medium | Severe | No exact location, contact-info redaction, privacy defaults |
| T6 | Stalking / persistent matching | Women | Medium | High | Block, safe lane, no profile browsing, no location history |
| T7 | Image-based abuse | Everyone | Medium | Severe | Consent-first, moderation before delivery, 24h retention, watermark |
| T8 | CSAM | Minors | Low but catastrophic | Severe | Hash matching, vendor classifier, NCMEC escalation, zero tolerance |
| T9 | Spam / bots / scams | Everyone | High | Medium | Turnstile, rate limits, device signals, spam filters |
| T10 | Ban evasion | Everyone | High | Medium | Privacy-preserving device signals, human review, appeals |
| T11 | Harassment across accounts | Women | Medium | High | Global blocklist, device-level restrictions, safe lane |
| T12 | Payment fraud / chargebacks | Business | Medium | Medium | Provider risk tools, idempotency, ledger, manual review |
| T13 | Account takeover | Everyone | Low | High | Passkeys, HttpOnly cookies, session rotation, device list |
| T14 | Data breach | Everyone | Low | Severe | Encryption, least privilege, secrets, audits, pen test |
| T15 | Self-harm / crisis | Vulnerable users | Medium | Severe | Detection, resources, escalation, human review |
| T16 | Illegal content | Everyone | Low | Severe | Moderation, law enforcement process, transparency |

---

## 2. Age assurance: the hardest problem

### 2.1 Launch (MVP)

- 18+ self-declaration + terms + privacy + safety acknowledgement.
- Device signals (privacy-preserving) to catch repeat minor accounts.
- Prominent reporting path: "This person seems under 18."
- Zero-tolerance ban + appeal; no refund of paid features if banned for age violation.
- A clear parent/guardian contact page.

### 2.2 Before paid growth

Add an age-estimation vendor:

- **Yoti** age estimation (face scan, no ID stored) or **Persona** / **VerifyMy**.
- Estimate age, not identity; do not store the selfie.
- If the estimate is under 18, block; if uncertain, require ID or block.
- Offer an appeal path with human review.
- Publish the method and false-positive rate in the safety center.
- Re-check on suspicious signals (reports, behavior, payment name mismatch).

### 2.3 Legal reality

Self-declaration is not enough for a high-risk 18+ social product at scale. The moment we buy
ads or launch in the EU/UK, we need a defensible age-assurance process. Budget for it from day one.

---

## 3. Women's safety

The user explicitly wants to attract women. The way to do that is not marketing; it is **designing
a place where women are not harassed**.

### 3.1 Product controls

| Control | Detail |
|---|---|
| **Text-first** | No camera, no face photo required. Photos are opt-in after trust. |
| **Safe Lane** | Priority + only matched with low-risk users; optional women-only pool. |
| **Mutual gender preference** | Never matched with someone who did not choose you. |
| **No unsolicited photos** | Photos require both consent + a threshold. |
| **Blur by default** | Any photo is blurred until tapped; no preview thumbnails in notifications. |
| **Instant eject** | A visible panic button ends chat, blocks, reports, and shows aftercare. |
| **No exact location** | Coarse city only; ghost mode. |
| **No public profile browsing** | You cannot browse women like a catalog. |
| **Connection requests off by default from strangers** | Only people you matched with. |
| **Female moderators** | At least 50% of the moderation team; a women's safety advisor. |
| **Report SLA** | High-risk reports (threats, sextortion, CSAM) reviewed within 1 hour, 24/7. |
| **Aftercare** | Calm screen with breathing, resources, and a "talk to a human" path. |
| **Blocklist** | Global, both directions, permanent. |
| **No "hot or not"** | No star ratings, no public popularity. |
| **Safety branding** | Publish report rates, response times, and actions taken. |

### 3.2 Community controls

- A women's advisory council (paid, diverse) reviews features before launch.
- Women-only game nights and campus events.
- "Bring a friend" invites for first-time users.
- A visible code of conduct with examples, not legalese.
- Moderator training on gender-based violence, sextortion, and trauma-informed responses.

### 3.3 What not to do

- Do not fake female users to attract men.
- Do not advertise "meet hot girls".
- Do not make women verify their gender publicly.
- Do not punish women for declining or leaving.
- Do not use "she's online now" pressure tactics.

---

## 4. Text safety

### 4.1 Pre-send and post-send

| Risk | Timing | Action |
|---|---|---|
| CSAM / sexual content involving minors | Pre-send | Block, ban, escalate |
| Threats of violence | Pre-send | Block, warn, human review |
| Doxxing / contact info | Pre-send | Redact or warn, log |
| Scam / crypto / money request | Pre-send | Warn, hold, human review |
| Hate / harassment | Post-send | Deliver with warning? No: delete + warn + review |
| Spam / links | Pre-send | Block links from new accounts, rate limit |
| Self-harm | Post-send | Show resources, escalate if imminent |

**Latency budget:** pre-send checks must complete in <150 ms p95, or the message is held with a
"checking..." state. Never silently drop a message; always tell the user.

### 4.2 Classifiers

- Vendor moderation API (OpenAI Moderation, Hive, Sightengine) for baseline.
- Custom rules for:
  - contact handles (`@`, phone numbers, "insta", "snap", "telegram");
  - money requests (UPI, PayPal, crypto, gift cards);
  - romance scam patterns ("my love", "investment", "customs fee");
  - threats and slurs in local languages;
  - minor indicators ("I'm 16", school grade, etc.).
- Human review for ambiguous cases.
- Log model version, confidence, and decision for audit.
- False-positive appeal path; a wrongly blocked message can be restored.

### 4.3 Link policy

- New accounts cannot send links for the first 24 hours / 5 chats.
- Allowlist safe domains (Wikipedia, Spotify, YouTube) later.
- Warn on external links; show the full domain.
- Never auto-preview a link (SSRF, tracking, NSFW).
- Shorteners blocked.

### 4.4 Contact-info redaction

- Detect phone numbers, emails, social handles, addresses.
- Show a warning: "This looks like personal contact info. Sharing it can identify you."
- Offer "Send anyway" only after a confirmation; the recipient sees a warning.
- For high-risk users (recent reports), redact by default.
- Never log the raw redacted value; store a hash/length for audit.

---

## 5. Image and media safety

### 5.1 The only acceptable pipeline

```
Client → API (request presigned upload)
API → validates permission, size, type, rate limit
Client → object storage (quarantine bucket)
Client → API (upload complete)
API → queue job
Worker → download, scan, strip EXIF, re-encode, classify
Worker → clean bucket + DB status
Realtime → photo.ready with short-lived signed URL
```

**Never serve an image before moderation.** Never store an image in Postgres. Never make the bucket
public. Never trust the client's content type.

### 5.2 Controls

- Allowlist: JPEG, PNG, WebP. No SVG, GIF (animated), HEIC, PDF, or video at launch.
- Max 5 MB, max 4096×4096, max 20 megapixels (decompression bomb guard).
- Verify magic bytes, not just extension.
- Re-encode with Pillow/ImageMagick to a clean WebP/AVIF; strip all metadata (EXIF, GPS, ICC,
  comments).
- Virus scan (ClamAV) and CSAM hash match (PhotoDNA or vendor).
- NSFW classifier; human review for borderline.
- Perceptual hash to detect known abusive images.
- Watermark with a hidden user-specific marker (forensic) where legal.
- Signed GET URLs: 5 minutes, single use, IP-bound where possible.
- Lifecycle: quarantine 24h; clean media 24h after match/end; hard delete.
- No public CDN URL; CDN only serves signed URLs.
- Notification previews never include the image.

### 5.3 Photo consent flow

1. Both users must have `allow_photos` on.
2. Threshold: 12 messages + 60 seconds (server-side).
3. Either can request unlock; the other must accept.
4. First photo is blurred; tap to reveal.
5. One photo per match at launch; no gallery.
6. A screenshot warning: "The other person may be able to screenshot. Only share what you are
   comfortable with."
7. Report/block instantly purges the photo from the recipient's view.

### 5.4 Voice notes

- Same pipeline: upload → scan → transcribe for moderation → deliver signed URL.
- Max 30s, mono, compressed.
- Transcript stored only for moderation, not displayed by default.
- Voice notes only after a connection or a trust threshold.
- Live voice calls: WebRTC, no recording by default, report button, consent to call.

---

## 6. Reports, blocks, bans, appeals

### 6.1 Report flow

1. User taps Report from a message, profile, game, or wall post.
2. Choose a reason: harassment, hate, sexual, spam, scam, self-harm, minor, other.
3. Optional note (500 chars).
4. Server snapshots the context: last 20 messages ± reported message, match metadata, game state.
5. Report is queued with a priority score.
6. Reporter sees "We received this. You can block them now."
7. Reported user is not notified of the report (unless a ban/action requires it).
8. Moderator reviews; action: no action, warn, remove content, 24h ban, permanent ban, escalate.
9. Reporter gets an outcome notification (without identifying the reported user).
10. Appeal link for the reported user.

### 6.2 Priority levels

| Priority | Examples | SLA |
|---|---|---|
| P0 | CSAM, imminent threat, sextortion, self-harm in progress | 1 hour, 24/7 |
| P1 | Harassment, hate, doxxing, stalking | 24 hours |
| P2 | Spam, scam, minor discomfort | 72 hours |
| P3 | Community wall reports | 7 days |

### 6.3 Blocks

- Instant, both directions, permanent.
- Removes the match, connection, and queue entries.
- No notification to the blocked user.
- Global across sessions/accounts where possible (privacy-preserving device signal).
- A blocked user cannot see the blocker's profile, wall posts, or games.
- Blocklist is retained for 1 year (or until account deletion, whichever is longer for safety).

### 6.4 Bans

- **Warning:** first minor offense; educational.
- **24-hour ban:** harassment, spam, repeated boundary violations.
- **7-day ban:** serious harassment, scam, doxxing.
- **Permanent ban:** CSAM, threats, sextortion, repeated evasion, minor.
- **Device-level ban:** for serious/repeat abuse; careful with shared devices; human review.
- Every ban has an audit log: who, when, why, evidence, reviewer.
- Appeals: one per 30 days; human review; outcome within 7 days.

### 6.5 Ban evasion

- Privacy-preserving device signals (hashed, rotated).
- Behavioral signals (typing patterns? no — too invasive; use account age, IP hash, payment
  fingerprint, device class).
- Manual review before device ban.
- Do not use facial recognition.
- Document the tradeoff in the privacy policy.

---

## 7. Scam and sextortion defense

### 7.1 Patterns

- "I'm not comfortable here, add me on WhatsApp/Telegram/Snap."
- "I need money for a visa / hospital / customs."
- "I made a lot of money with this crypto platform."
- "Send a photo first, then I'll send mine."
- "I have your photos; pay me or I'll share them."
- Fake job/scholarship offers, OTP theft.

### 7.2 Controls

- In-chat interstitial: "Never send money or codes to someone you met here."
- Detect and warn on off-platform requests.
- Detect and warn on money/crypto terms.
- Detect and warn on "send a photo" before the unlock threshold.
- A dedicated "I'm being scammed" flow with steps, evidence preservation, and reporting.
- Sextortion resources: stop paying, save evidence, report, block, talk to someone.
- Partner with local cybercrime resources; publish guides.
- No payment to users inside the app; gifts are cosmetics only.

### 7.3 Education

- Onboarding safety quiz (3 taps).
- Safety center with short guides.
- A "before you share a photo" checklist.
- A "before you meet" checklist.
- Mental health resources by country.

---

## 8. Privacy by design

### 8.1 Data minimization

| Data | Store? | Retention |
|---|---|---|
| Raw IP | No | — |
| Daily HMAC IP | Yes | 30 days |
| Email | Optional, encrypted | Until account deletion |
| Exact birthdate | No | — |
| Age band | Optional | Until deletion |
| Exact GPS | No | — |
| City bucket | Optional | Until deletion |
| Messages | Yes | 30 days (default) |
| Photos | Yes, private | 24h after match ends |
| Reports + evidence | Yes | 1 year |
| Consent | Yes | 3 years |
| Blocks | Yes | 1 year |
| Analytics events | Aggregated/pseudonymous | 13 months |
| Moderation logs | Yes | 2 years |
| Payment records | Provider + minimal ledger | 7 years (tax) |

### 8.2 User controls

- Delete session.
- Delete account and data (with a grace period).
- Export data (JSON/CSV).
- Withdraw consent (ends session).
- Disable location, gender display, wall presence.
- Clear chat history.
- Manage devices/sessions.
- Opt out of analytics/marketing.
- Appeal moderation decisions.

### 8.3 Security baseline

- TLS everywhere; HSTS; secure cookies.
- CSP, X-Frame-Options, Referrer-Policy, Permissions-Policy.
- CSRF protection for state-changing HTTP; WS origin check.
- Rate limits per IP/session/account.
- Passwords never stored (passkeys/magic links).
- Secrets in a manager; rotation; no secrets in git.
- Dependency scanning; lockfiles; SBOM.
- Least-privilege DB roles; separate read/write where possible.
- Encryption at rest for sensitive fields (email, recovery codes).
- Audit logs for admin actions.
- Backups encrypted; restore tested.
- Pen test before launch; bug bounty after.

### 8.4 Compliance map

| Regime | Trigger | Key obligations |
|---|---|---|
| GDPR / UK GDPR | EU/UK users | Lawful basis, DSAR, retention, DPO, breach notice |
| CCPA/CPRA | California users | Notice, opt-out, deletion |
| India DPDP | India users | Consent, notice, data principal rights |
| DSA / OSA | EU/UK | Risk assessment, transparency, reporting, age protection |
| COPPA | US under-13 | Not applicable if 18+; still guard against minors |
| PCI DSS | Payments | Use provider; never store card data |
| NCMEC | CSAM | Report and preserve evidence |

**Note:** This is not legal advice. A lawyer must review the terms, privacy policy, age gate, and
moderation process before launch.

---

## 9. Moderation operations

### 9.1 Team

- Head of Trust & Safety (full-time before launch).
- 2–4 moderators (24/7 coverage via shifts or vendor).
- At least 50% women; multilingual.
- A clinical advisor for self-harm/crisis.
- A legal advisor for law enforcement/CSAM.

### 9.2 Tooling

- Queue with priority, filters, and SLA timers.
- Evidence viewer: messages, images, game state, report history, account history.
- Actions: warn, remove, ban, restrict, escalate, appeal.
- Audit log: every action, reason, reviewer, timestamp.
- Appeal queue.
- CSAM escalation workflow with hash preservation and NCMEC report.
- Law enforcement request portal with legal review.
- Moderator wellbeing: blur by default, rotation, counseling.

### 9.3 Metrics

- Reports per 1,000 matches.
- % reports reviewed within SLA.
- % actioned vs no action.
- Appeal rate and overturn rate.
- Repeat offender rate.
- Time to first response for P0.
- Moderator false-positive rate.
- User safety perception (survey).
- CSAM incidents and response time.

---

## 10. Incident response

| Severity | Example | Response |
|---|---|---|
| SEV1 | Data breach, CSAM wave, active threat | Page on-call, contain, legal, notify, public statement |
| SEV2 | Harassment campaign, major outage, payment failure | On-call, status page, fix, postmortem |
| SEV3 | Single report backlog, minor bug | Ticket, fix within SLA |
| SEV4 | Cosmetic issue | Backlog |

Runbooks:

- Data breach: contain, assess, notify DPA within 72h, notify users, postmortem.
- CSAM: preserve evidence, do not download/distribute, report to NCMEC, law enforcement, legal.
- Threat to life: contact emergency services if imminent; preserve evidence; safety team.
- Sextortion: preserve evidence, support user, report, block, law enforcement.
- Outage: status page, communicate, fail closed for safety-critical paths.
- Payment incident: provider, ledger reconciliation, refunds.

---

## 11. Acceptance tests

- [ ] A user cannot create a session without 18+ confirmation and current terms.
- [ ] A reported message is snapshotted and visible to a moderator.
- [ ] A block removes both users from each other's queue, matches, and connections.
- [ ] A photo cannot be delivered before moderation returns clean.
- [ ] EXIF/GPS is stripped from every uploaded image.
- [ ] A signed URL expires after 5 minutes.
- [ ] A user can export and delete their data.
- [ ] A banned user cannot create a new session with the same device signal without review.
- [ ] P0 reports page the on-call and are reviewed within 1 hour.
- [ ] A minor report triggers immediate restriction and human review.
- [ ] A scam opener is warned/held before delivery.
- [ ] Location is never more precise than a city bucket.
- [ ] No raw IP or exact GPS appears in logs.
- [ ] An appeal is reviewed by a different moderator than the original action.
- [ ] A moderator action is recorded in the audit log.
- [ ] Quiet hours suppress non-safety notifications.
- [ ] A CSAM hash match is escalated without redistributing the content.
