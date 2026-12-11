# 09 — UI and design system

The visual target is **Jellykit**: cream paper, warm ink, soft strawberry accents, generous rounded
cards, pill buttons, tiny icon tiles, and a calm, playful confidence. Not neon dating-app energy.
Not glassmorphism. Not a wall of gradients.

The product target is **emotional safety**. Every screen should feel like a quiet corner of the
internet where you can be a little weird.

---

## 1. Design thesis

1. **Soft, not childish.** Rounded and warm, but with real typography and spacing.
2. **One accent per screen.** Strawberry pink is the signature; mint and butter are supporting.
3. **Paper, not glass.** Flat cream surfaces, subtle borders, soft shadows. No frosted glass.
4. **Human, not corporate.** Hand-drawn avatars, stickers, and small imperfections.
5. **Mobile-first at 360px.** Thumb zones, safe areas, keyboard-aware.
6. **Motion with meaning.** 120–220ms, ease-out; reduced-motion respected.
7. **Dark mode is a first-class theme**, not an inversion.
8. **No dark patterns.** No fake urgency, no hidden costs, no guilt.

---

## 2. Visual language

### 2.1 Color

Base palette from the existing `tokens.css`:

```css
:root {
  /* surfaces */
  --color-cream: #f4f0e8;
  --color-paper: #fffdf9;
  --color-ink: #2b2521;
  --color-muted: #7d7269;
  --color-line: #e7dfd2;

  /* accents */
  --color-pink: #ffb3c6;
  --color-pink-soft: #ffe0e8;
  --color-pink-deep: #e76f8e;
  --color-mint-soft: #d8eee5;
  --color-butter: #ffe8a3;
  --color-lilac: #ddd0ff;
  --color-sky: #cfe8ff;

  /* semantic */
  --color-success: #4f9d7a;
  --color-warning: #c98a2e;
  --color-danger: #c95252;
  --color-info: #4f7fa8;
}
```

Rules:

- Every color in a component must reference a token. No raw hex in components.
- Text on cream/paper is `--color-ink`; secondary text is `--color-muted`.
- Pink is an accent, not a background for long text.
- Danger is reserved for safety actions; don't use red for ordinary buttons.
- Dark themes redefine the same semantic tokens; components never branch on theme.

### 2.2 Typography

- **Display / headings:** a warm serif or high-quality rounded sans. The current frontend uses
  Fraunces (serif) + DM Sans (sans) in `chatter2`; that is a good direction.
- **Body / UI:** DM Sans or a similar geometric-humanist sans.
- **Mono:** IBM Plex Mono for timestamps, codes, and game scores.
- **Scale:** 12 / 14 / 16 / 18 / 22 / 28 / 36 / 48.
- **Line height:** 1.5 body, 1.15 headings.
- **Letter spacing:** -0.01em headings, 0 body.
- **Max line length:** 68 characters for reading; chat bubbles 60.

### 2.3 Spacing

4px base: 4, 8, 12, 16, 20, 24, 32, 40, 48, 64.
Use `gap` and padding, not margins, for layout.

### 2.4 Radii

- Cards: 24px (`--radius-card`).
- Buttons: pill (`999px`).
- Inputs: 16px.
- Chat bubbles: 20px with a 6px tail corner.
- Avatars: circle or squircle (28% radius).
- Game tiles: 20px.

### 2.5 Shadows

- Soft: `0 18px 40px rgba(90,70,60,0.10)`.
- Card hover: `0 10px 24px rgba(90,70,60,0.12)`.
- No harsh black shadows.
- Dark theme uses a soft glow instead of a shadow.

### 2.6 Motion

- Fast: 120ms ease-out for taps.
- Standard: 180ms ease-out for transitions.
- Slow: 280ms for match celebration.
- Respect `prefers-reduced-motion`: replace movement with opacity.
- No infinite bouncing; no parallax on chat.

---

## 3. Themes

Themes are **data**, not code branches. Each theme is a set of semantic token overrides.

| Theme | Mood | Palette | Who it's for |
|---|---|---|---|
| **Strawberry Milk** | Default, warm, playful | cream, pink, mint | Everyone |
| **Midnight Rose** | Dark, romantic, late-night | ink, plum, rose | 2am crowd |
| **Matcha Cloud** | Calm, soft, study | cream, matcha, sage | Cozy/study |
| **Peach Fizz** | Sunny, flirty | peach, coral, butter | Flirty mode |
| **Blue Hour** | Cool, calm, introspective | navy, sky, lavender | Deep talk |
| **Cyber Petal** | Playful, neon accents | dark, magenta, cyan | Gaming |
| **Paper White** | Minimal, accessible | white, black, one accent | High contrast |
| **Dyslexia Friendly** | Warm, readable | cream, dark ink, wide spacing | Accessibility |

### 3.1 Theme structure

```css
[data-theme="midnight-rose"] {
  --color-cream: #1c1418;
  --color-paper: #261b21;
  --color-ink: #f7ecef;
  --color-muted: #b9a3ab;
  --color-line: #3a2a32;
  --color-pink: #d98aa4;
  --color-pink-soft: #3a222c;
  --color-pink-deep: #f0a3ba;
  --color-mint-soft: #24342e;
  --shadow-soft: 0 18px 40px rgba(0,0,0,0.35);
}
```

### 3.2 Theme Studio

- Grid of theme cards with a live mini-preview.
- "Apply" is instant; "Save" persists.
- Unlockables: some themes earned via games/kindness, some Pro.
- User can customize: background pattern, bubble color, font (within accessibility limits),
  avatar frame, soundscape.
- All themes must pass WCAG AA contrast before release.
- A "Randomize" button for fun; a "Reset" button.

---

## 4. Screen map

```
Landing / 18+ gate
  └─ Onboarding (name → vibe → interests → intent → preferences → avatar)
       └─ Home / Lobby
            ├─ Find someone (queue)
            │    └─ Match intro (vibe card + icebreaker)
            │         └─ Chat
            │              ├─ Game room
            │              ├─ Photo unlock
            │              ├─ Report / Block / Eject
            │              └─ Chat end → rating → Spark
            ├─ Play first (game queue)
            ├─ Connections
            │    ├─ Connection thread
            │    ├─ Duo Room
            │    └─ Couple Quest
            ├─ Echoes (wall)
            │    ├─ Post detail
            │    ├─ Create post
            │    └─ Poll / dedication
            ├─ Profile / Vibe Card
            │    ├─ Themes
            │    ├─ Stickers / frames
            │    └─ Privacy
            ├─ Notifications
            └─ Settings / Safety Center
```

---

## 5. Components

### 5.1 Core

| Component | Notes |
|---|---|
| `Button` | primary (pink), secondary (outline), ghost, danger; loading state; 44px min |
| `IconButton` | 44×44; tooltip; aria-label |
| `Input` | label, hint, error; 16px radius; focus ring |
| `Textarea` | auto-grow; character count |
| `Card` | paper, 24px radius, soft shadow |
| `Chip` | selectable; used for interests/vibes |
| `Avatar` | generated illustration; status ring |
| `Badge` | stamp, streak, pro, new |
| `Modal` | focus trap; escape; mobile bottom sheet |
| `Toast` | 4s; aria-live |
| `Skeleton` | shimmer respects reduced motion |
| `EmptyState` | illustration + one action |
| `ErrorState` | human message + retry |
| `Tabs` | underline or pill |
| `Progress` | onboarding, streak, quest |
| `Tooltip` | keyboard accessible |

### 5.2 Chat

| Component | Notes |
|---|---|
| `ChatHeader` | avatar, name, mood, online dot, menu |
| `MessageList` | virtualized after 200 messages; date separators |
| `MessageBubble` | mine/theirs/system; timestamps; delivery state |
| `TypingIndicator` | three dots; respects reduced motion |
| `Composer` | text, emoji, GIF, games, voice; send |
| `IcebreakerCard` | 3 prompts; tap to send |
| `GameInviteCard` | accept/decline |
| `GameResultCard` | score, rematch |
| `PhotoUnlockCard` | consent, blur, timer |
| `PresenceBanner` | "They stepped away" |
| `SafetyBar` | report/block/eject always reachable |
| `EndChatSheet` | reasons: leave, skip, not a vibe, safety |
| `RatingSheet` | would talk again + stamps |
| `SparkSheet` | mutual yes celebration |

### 5.3 Matching

| Component | Notes |
|---|---|
| `QueueScreen` | honest wait, position, cancel, "play while you wait" |
| `MatchIntro` | both vibe cards, shared interests, "say hi" |
| `VibeCard` | compact profile |
| `MatchingAnimation` | soft pulses, not a slot machine |
| `NoMatchState` | alternatives: game queue, Echoes, invite a friend |

### 5.4 Games

| Component | Notes |
|---|---|
| `GameLobby` | game tiles, invite status |
| `GameBoard` | responsive, 360px first |
| `TurnTimer` | server-synced; visual + text |
| `ScoreBar` | both players |
| `GameChat` | quick reactions + chat toggle |
| `GameResult` | winner, scores, rematch, share card |
| `TierPicker` | Cozy / Flirty / After Dark |
| `AftercareCard` | check-in, break, report |

### 5.5 Echoes

| Component | Notes |
|---|---|
| `WallFeed` | cards; no infinite scroll? paginated "load more" |
| `PostCard` | category chip, body, reactions, replies |
| `PostComposer` | category, text, poll, image, content warning |
| `ReactionBar` | heart, laugh, hug, wow; no dislike |
| `PollCard` | live results after vote |
| `ModerationNote` | "Reviewed by a human" |
| `ReportSheet` | reasons + note |

### 5.6 Connections / Couple

| Component | Notes |
|---|---|
| `ConnectionList` | avatar, name, streak, last chat |
| `ConnectionCard` | category, note, actions |
| `OrbitView` | constellation of connections |
| `DuoRoom` | theme, daily question, memory jar, games |
| `CoupleQuest` | 30-day path, day cards |
| `MemoryJar` | saved moments |
| `WeatherCheck` | sun/cloud/storm, no score |

---

## 6. Chat screen anatomy (mobile)

**The quiet-chat rule.** The screen should feel like two people and a message box, not a control
panel. One header, one options menu, one composer. Safety is one tap away, not permanent chrome.

```
┌──────────────────────────────┐
│ (avatar) moonfox   ● online  │  header: identity + presence only
│                    2:14      │
│                    🛡  ⋯     │  safety + options icons
├──────────────────────────────┤
│                              │
│  Say hi to moonfox.          │  empty state: one line
│  [✨ Need a first line?]     │  optional deck
│                              │
│  ┌──────────────────┐        │
│  │ hey! horror fan? │        │  their bubble
│  └──────────────────┘        │
│         ┌──────────────────┐ │
│         │ absolutely.     │ │  my bubble
│         └──────────────────┘ │
│                              │
│  [•••]                       │  typing: dots only
├──────────────────────────────┤
│ [ message… ]      [✨] [↑]   │  composer
└──────────────────────────────┘
```

Rules:

- No duplicate top bar, no “Stranger” tag, no second End button, no per-message timestamps in the
  active chat, and no visible keyboard instructions.
- The safety actions are never hidden behind a long-press only. Report, block, and end live in the
  `⋯` menu; the shield opens the full safety/session drawer.
- The composer grows to 4 lines, then scrolls. The icebreaker button is an icon, not a label.
- Send is disabled when empty; no fake "sent" state.
- Optimistic messages show a subtle state until acked; failed messages show retry.
- New messages auto-scroll only if the user is near the bottom; otherwise show a "new messages" pill.
- The empty state is one sentence; never a card full of instructions.

---

## 7. Game screen anatomy

- Board occupies the center; players at top; timer at top-right.
- Chat is a collapsible drawer, not a separate screen.
- Reactions float; no confetti if reduced motion.
- Result card is shareable as an image (no personal data).
- "Rematch" and "Back to chat" are equal-weight buttons.
- For hidden-info games, the spectator view is explicitly labeled and never shows cards.

---

## 8. Echoes wall anatomy

- A calm, editorial layout, not a Twitter clone.
- Category chips: Confession, Rant, Shout-out, Question, Poll, Dedication, Missed Connection.
- A "Today's prompt" card at the top.
- Post cards have generous whitespace, a category color, and a small "human reviewed" mark.
- Reactions are gentle: heart, hug, laugh, wow. No downvote.
- Replies are threaded one level deep at launch.
- Content warnings blur the body until tapped.
- A persistent "Resources" card for mental health.

---

## 9. Microcopy

Tone: warm, direct, a little playful. Never corporate, never crude, never manipulative.

| Situation | Copy |
|---|---|
| Age gate | "Chatter is for adults 18 and over. Please confirm you're 18+." |
| Name suggestions | "moonfox", "softchaos", "latteghost" |
| Empty queue | "It's quiet right now. Want to play a quick game while you wait?" |
| Match found | "You both like horror films and 2am talks." |
| First message prompt | "Try: 'What's your most controversial movie opinion?'" |
| Partner leaves | "They left the chat. Want to meet someone new?" |
| Report | "You don't have to explain. We'll take it from here." |
| Block | "Blocked. You won't see them again." |
| Eject | "You're out. Take a breath. We're here if you want to talk to someone." |
| Rating | "How was the vibe? Your answer is private." |
| One-sided spark | (nothing — silence is kinder) |
| Mutual spark | "You both felt it. Want to keep talking?" |
| Streak risk | "Your garden misses you. One minute?" |
| Error | "That didn't send. Try again?" |
| Moderation wait | "We're checking this photo. It usually takes a few seconds." |
| Safety center | "You owe strangers nothing. Leaving is always allowed." |

Avoid: "Don't miss out!", "Hot singles", "You'll regret it", "Last chance", "Someone is waiting
for you" (when nobody is), "Your streak will die".

---

## 10. Accessibility

- WCAG AA contrast for all themes.
- Keyboard: all interactive elements reachable; visible focus ring.
- Screen readers: labels for icon buttons; live regions for new messages/typing.
- Reduced motion: no parallax, no confetti, no auto-playing video.
- Font size: rem-based; supports 200% zoom.
- Touch targets: min 44×44.
- Color is never the only signal (online status also has text).
- Captions/transcripts for voice notes (later).
- Dyslexia-friendly theme and font option.
- No autoplay audio.
- Test at 360px width, landscape, and with the keyboard open.

---

## 11. Art direction

- **Avatars:** hand-drawn, inclusive, weird-cute creatures and people. No AI faces. A consistent
  illustrator or a small art team.
- **Stickers:** expressive, slightly imperfect, local humor. Commission artists; credit them.
- **Backgrounds:** paper textures, soft gradients, tiny doodles. Not stock photos.
- **Icons:** 1.5px stroke, rounded, consistent grid. Use a small local icon set, not a huge library.
- **Illustrations:** one per empty state; warm, funny, never sad-shaming.
- **Sound:** optional; soft pops, chimes, rain. No loud notifications.
- **Brand mark:** a speech bubble with a tiny spark; works at 16px.

---

## 12. Anti-patterns

| Don't | Why |
|---|---|
| 12 accent colors on one screen | Visual chaos; feels cheap |
| Glassmorphism + neon gradients | Trendy but cold; not Jellykit |
| Infinite swipe cards of faces | Looks contest; anxiety |
| Red notification dots everywhere | Anxiety, dark pattern |
| Fake "someone is typing" | Trust destruction |
| Confetti on every action | Cheap, overwhelming |
| Tiny 12px text on mobile | Unreadable |
| Hidden safety actions | Dangerous |
| Auto-playing voice/video | Privacy, surprise |
| Modal after modal | Fatigue |
| "Rate me" prompts after every chat | Pressure, retaliation |
| Public like counts | Popularity contest |
| Emoji-only navigation | Ambiguous, inaccessible |

---

## 13. Design acceptance tests

- [ ] Every color/radius/shadow comes from `tokens.css`; no hardcoded hex in components.
- [ ] The app is usable at 360px width with one hand.
- [ ] All themes pass WCAG AA contrast.
- [ ] Keyboard-only user can complete onboarding, send a message, and report someone.
- [ ] Screen reader announces new messages and typing state.
- [ ] Reduced-motion mode removes all non-essential animation.
- [ ] Chat safety actions are reachable in ≤2 taps.
- [ ] No layout shift when the keyboard opens.
- [ ] Dark mode has no pure-black-on-pure-white flashes.
- [ ] Every async action has loading, empty, and error states.
- [ ] Every destructive action has a confirmation or an undo.
- [ ] The match animation is under 2 seconds and skippable.
