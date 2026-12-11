import type { EndedState, ReportCategory } from "./types";

const ADJECTIVES = [
  "quiet",
  "velvet",
  "sunny",
  "clever",
  "cosmic",
  "amber",
  "mellow",
  "brave",
  "lunar",
  "peachy",
  "soft",
  "wild",
  "cozy",
  "electric",
  "misty",
  "golden",
];

const NOUNS = [
  "comet",
  "mango",
  "sparrow",
  "cloud",
  "ember",
  "otter",
  "willow",
  "signal",
  "pebble",
  "harbor",
  "finch",
  "meadow",
  "cactus",
  "orbit",
  "ripple",
  "pixel",
];

const RESERVED = new Set([
  "admin",
  "administrator",
  "chatter",
  "moderator",
  "mod",
  "official",
  "staff",
  "support",
  "system",
  "you",
  "stranger",
]);

export const NAME_PATTERN = /^[A-Za-z0-9][A-Za-z0-9 _-]{0,22}[A-Za-z0-9]$/;

function pick<T>(values: T[]): T {
  return values[Math.floor(Math.random() * values.length)];
}

export function randomDisplayName(): string {
  return `${pick(ADJECTIVES).replace(/^./, (letter) => letter.toUpperCase())}${pick(
    NOUNS,
  ).replace(/^./, (letter) => letter.toUpperCase())}`;
}

export function displayNameSuggestions(count = 3): string[] {
  const names = new Set<string>();
  let guard = 0;
  while (names.size < count && guard < 60) {
    names.add(randomDisplayName());
    guard += 1;
  }
  return [...names];
}

export function validateDisplayName(raw: string): string | null {
  const value = raw.trim().replace(/\s+/g, " ");
  if (value.length < 2) return "Give yourself at least two characters.";
  if (value.length > 24) return "Keep it under 24 characters.";
  if (!NAME_PATTERN.test(value)) {
    return "Use letters, numbers, spaces, hyphens or underscores. Start and end with a letter or number.";
  }
  if (RESERVED.has(value.toLowerCase())) {
    return "That name is reserved. Pick another one.";
  }
  return null;
}

export interface ReportOption {
  value: ReportCategory;
  label: string;
  hint: string;
}

export const REPORT_CATEGORIES: ReportOption[] = [
  {
    value: "harassment",
    label: "Harassment",
    hint: "Bullying, threats, stalking or repeated unwanted contact.",
  },
  {
    value: "hate",
    label: "Hate speech",
    hint: "Slurs, discrimination or attacks on who someone is.",
  },
  {
    value: "sexual",
    label: "Sexual content",
    hint: "Sexual messages, requests or pressure.",
  },
  {
    value: "spam",
    label: "Spam",
    hint: "Ads, scams, phishing or impersonation.",
  },
  {
    value: "scam",
    label: "Scam or money request",
    hint: "Gift cards, crypto, links or urgent money requests.",
  },
  {
    value: "self_harm",
    label: "Self-harm concern",
    hint: "Someone may be at immediate risk. Contact local emergency services too.",
  },
  {
    value: "other",
    label: "Something else",
    hint: "Anything that made you feel unsafe or unwelcome.",
  },
];

export const STARTER_PROMPTS = [
  "What's the best thing that happened today?",
  "What's a small thing you're looking forward to?",
  "What song have you had on repeat lately?",
];

export interface EndedCopy {
  title: string;
  body: string;
  tone: "warm" | "safe" | "lost";
}

export function sparkExpiryLabel(expiresAt: string, now = Date.now()): string {
  const remaining = new Date(expiresAt).getTime() - now;
  if (!Number.isFinite(remaining)) return "fades soon";
  if (remaining <= 0) return "expired";
  const days = Math.ceil(remaining / 86_400_000);
  return days <= 1 ? "fades today" : `fades in ${days} days`;
}

export function endedCopy(ended: EndedState): EndedCopy {
  const partner = ended.partnerName ? ended.partnerName : "they";
  if (ended.reason === "reported") {
    if (ended.by !== "you") {
      // Reports are private. The person who was reported is never told, and
      // must not see the reporter's receipt or the frozen-connection detail.
      return ended.fromConnection
        ? {
            title: "That room is closed.",
            body: "This saved connection has ended. Take a breath, and meet someone new whenever you're ready.",
            tone: "lost",
          }
        : {
            title: "This chat has ended.",
            body: "The conversation is closed. Take a breath, and meet someone new whenever you're ready.",
            tone: "lost",
          };
    }
    return {
      title: "Thank you for telling us.",
      body:
        "That chat is over and the report is with our safety team. We keep reports private and anonymous." +
        (ended.fromConnection ? " This connection has been closed for now." : ""),
      tone: "safe",
    };
  }
  if (ended.reason === "blocked") {
    return {
      title: "Blocked. You're done here.",
      body:
        `${partner} won't be matched with you again. You never owe anyone an explanation.` +
        (ended.fromConnection ? " This connection has been removed." : ""),
      tone: "safe",
    };
  }
  if (ended.fromConnection) {
    return {
      title: "That room is closed.",
      body: `Your connection with ${partner} is still saved. Ring again whenever you're both online, or meet someone new.`,
      tone: "warm",
    };
  }
  if (ended.reason === "partner_lost") {
    return {
      title: "The connection was lost.",
      body: "The stranger didn't make it back in time, so this chat closed. That's not on you.",
      tone: "lost",
    };
  }
  if (ended.reason === "timeout") {
    return {
      title: "This chat timed out.",
      body: "Nobody was around for a while, so we closed it to keep the place tidy.",
      tone: "lost",
    };
  }
  if (ended.reason === "shutdown") {
    return {
      title: "We had to close this one.",
      body: "Chatter restarted. Your next conversation can start right away.",
      tone: "lost",
    };
  }
  if (ended.by === "you") {
    return {
      title: "You left the chat.",
      body: "No explanation needed. The stranger has been told, and you're free to meet someone new.",
      tone: "warm",
    };
  }
  if (ended.by === "stranger") {
    return {
      title: "The stranger left.",
      body: "Endings are normal here. Take a breath and meet someone new whenever you're ready.",
      tone: "warm",
    };
  }
  return {
    title: "This chat has ended.",
    body: "Start fresh with a new stranger whenever you're ready.",
    tone: "warm",
  };
}
