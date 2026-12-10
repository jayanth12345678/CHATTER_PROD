import {
  ArrowRight,
  ArrowUpRight,
  Check,
  DoorOpen,
  Fingerprint,
  Heart,
  Lock,
  MessageCircle,
  Quote,
  ShieldCheck,
  Shuffle,
  Sparkles,
  Users,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Avatar } from "../components/Avatar";
import { StatsRow } from "../components/StatsRow";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useStats } from "../hooks/useStats";
import { STARTER_PROMPTS } from "../lib/chatCopy";

const MARQUEE = [
  "No profiles",
  "No swipes",
  "One conversation at a time",
  "Kindness required",
  "18+ only",
  "Leave whenever",
  "No photos",
  "Strangers, not followers",
  "End or block anytime",
];

const FAQ = [
  {
    question: "Is Chatter really anonymous?",
    answer:
      "You get a temporary display name and a cookie-only session. No email, phone number, photo, or social login. Chatter does not build a profile of you. Messages in an active chat are stored so a dropped connection can resume; they are deleted 30 days after the chat ends.",
  },
  {
    question: "Who can use Chatter?",
    answer:
      "Adults aged 18 and over. You confirm your age and accept the Terms of Use, Privacy Policy and Community Guidelines before your first chat. If a policy changes, you are asked to accept the new version before joining the queue again.",
  },
  {
    question: "What happens when someone leaves?",
    answer:
      "Either person can end the chat, and both sides are told. You can then meet someone new. If a connection drops, the chat is held for 25 seconds so the missing person can return with the history intact.",
  },
  {
    question: "Can I avoid someone I have already met?",
    answer:
      "Yes. Blocking ends the chat immediately and prevents that pair from ever being matched again. Reporting also ends the chat and files a private report for the safety team.",
  },
  {
    question: "Does someone read my messages?",
    answer:
      "No one reads every message. Reports are reviewed by a human when needed. Chatter is not a monitoring service, an emergency service, or a crisis line — if someone is in immediate danger, contact your local emergency number.",
  },
  {
    question: "Is it free?",
    answer:
      "Yes. No account, no subscription, no paid queue. You show up, you chat, you leave. That is the whole product.",
  },
  {
    question: "What data do you keep?",
    answer:
      "A minimal session record, consent records, match and message history during a chat and for 30 days after it ends, and reports for up to 180 days for safety review. The Privacy Policy explains each category and the retention window.",
  },
];

const HOW_IT_WORKS = [
  {
    number: "01",
    title: "Show up as a name",
    body: "Pick a throwaway name or borrow one of ours. There is no profile to build, no photo to choose, and nothing that links the chat back to the real you.",
    tint: "yellow",
    icon: Fingerprint,
  },
  {
    number: "02",
    title: "Let the queue decide",
    body: "We pair two adults at random, one conversation at a time. No swiping, no browsing, no choosing people like products on a shelf.",
    tint: "mint",
    icon: Shuffle,
  },
  {
    number: "03",
    title: "Leave on your terms",
    body: "Stay while it feels good. End the chat, report a problem, or block and meet someone new. You never owe a stranger an explanation.",
    tint: "lilac",
    icon: DoorOpen,
  },
];

export function LandingPage() {
  useDocumentTitle("Chatter — anonymous 1:1 chat for adults");
  const { stats } = useStats();

  return (
    <main id="main">
      <section className="hero container">
        <div className="hero-copy">
          <span className="eyebrow">
            <span className="eyebrow-dot" aria-hidden />
            A quieter corner of the internet
          </span>
          <h1>
            Meet a stranger.
            <br />
            Stay a <span className="hl serif-italic">stranger.</span>
          </h1>
          <p className="hero-lede">
            Anonymous one-to-one chat for adults. No account, no photos, no
            follower count. Just you, one other person, and whatever you feel
            like talking about.
          </p>
          <div className="hero-actions">
            <Link to="/chat" className="btn btn-primary btn-lg">
              Meet someone
              <ArrowUpRight size={18} aria-hidden />
            </Link>
            <Link to="/legal/guidelines" className="btn btn-ghost btn-lg">
              Read the house rules
              <ArrowRight size={17} aria-hidden />
            </Link>
          </div>
          <ul className="trust-list" aria-label="What to expect">
            <li>
              <Check size={14} aria-hidden /> 18+ only, always
            </li>
            <li>
              <Check size={14} aria-hidden /> No account, ever
            </li>
            <li>
              <Check size={14} aria-hidden /> End or block anytime
            </li>
          </ul>
          <div className="hero-stats">
            <span className="mono">Right now</span>
            <StatsRow stats={stats} variant="chips" />
          </div>
        </div>

        <div className="hero-stage" aria-label="An example Chatter conversation">
          <span className="hero-blob" aria-hidden />
          <span className="hero-spark hero-spark-one" aria-hidden>
            ✦
          </span>
          <span className="hero-spark hero-spark-two" aria-hidden>
            ✧
          </span>

          <div className="demo-card">
            <div className="demo-chrome">
              <span className="demo-dots" aria-hidden>
                <i />
                <i />
                <i />
              </span>
              <span className="demo-url">
                <Lock size={10} aria-hidden />
                anonymous room
              </span>
            </div>
            <div className="demo-head">
              <Avatar name="VelvetComet" size="sm" status="online" />
              <div className="demo-person">
                <strong>VelvetComet</strong>
                <span>
                  <i className="online-dot" aria-hidden />
                  a stranger, online
                </span>
              </div>
              <span className="demo-timer mono">02:14</span>
            </div>
            <div className="demo-thread">
              <div className="demo-bubble demo-bubble-stranger">
                okay, important question: best late-night snack?
              </div>
              <div className="demo-bubble demo-bubble-you">
                cold leftover pasta. i will not be taking questions.
              </div>
              <div className="demo-bubble demo-bubble-stranger">
                correct answer. this is going well.
              </div>
              <div className="demo-typing">
                <span className="typing-dots" aria-hidden>
                  <i />
                  <i />
                  <i />
                </span>
                VelvetComet is typing
              </div>
            </div>
            <div className="demo-composer">
              <span>Say something kind…</span>
              <span className="demo-send" aria-hidden>
                <ArrowUpRight size={16} />
              </span>
            </div>
          </div>

          <span className="sticker sticker-float sticker-one">
            <Sparkles size={13} aria-hidden /> No profiles
          </span>
          <span className="sticker sticker-mint sticker-float sticker-two">
            <Lock size={13} aria-hidden /> End anytime
          </span>
          <div className="hero-note">
            <DoorOpen size={15} aria-hidden />
            <span>
              Either person can leave.
              <strong> No hard feelings.</strong>
            </span>
          </div>
          <div className="hero-footnote">
            <span className="mono">18+</span>
            <span>No photos. No permanent history.</span>
          </div>
        </div>
      </section>

      <div className="ribbon" aria-hidden>
        <div className="ribbon-track">
          {[...MARQUEE, ...MARQUEE].map((item, index) => (
            <span key={`${item}-${index}`}>
              {item}
              <i>✦</i>
            </span>
          ))}
        </div>
      </div>

      <section className="section container" id="how-it-works">
        <div className="section-head">
          <span className="eyebrow">
            <Users size={13} aria-hidden />
            How it works
          </span>
          <h2>Three small steps. No performance.</h2>
          <p>
            There is no profile to perfect here. The whole experience is built
            to get you into a real conversation and back out again, safely.
          </p>
        </div>
        <div className="how-grid">
          {HOW_IT_WORKS.map((step) => {
            const Icon = step.icon;
            return (
              <article
                className={`step-card step-${step.tint}`}
                key={step.number}
              >
                <span className="step-number mono">{step.number}</span>
                <span className="step-icon" aria-hidden>
                  <Icon size={22} />
                </span>
                <h3>{step.title}</h3>
                <p>{step.body}</p>
              </article>
            );
          })}
        </div>
        <div className="how-foot">
          <Link to="/chat" className="btn btn-ink">
            Take me to the queue
            <ArrowUpRight size={16} aria-hidden />
          </Link>
          <span className="mono">No sign-up. About 20 seconds to a match.</span>
        </div>
      </section>

      <section className="section container" id="safety">
        <div className="safety-panel">
          <div className="safety-copy">
            <span className="eyebrow safety-eyebrow">
              <ShieldCheck size={13} aria-hidden />
              Safety, built in
            </span>
            <h2>
              Anonymity is the point.
              <br />
              <span className="serif-italic">Safety is the rule.</span>
            </h2>
            <p>
              An anonymous room still needs a door you can lock. Chatter keeps
              the safety tools visible, the data minimal, and the exit one click
              away.
            </p>
            <div className="safety-actions">
              <Link to="/legal/safety" className="btn btn-primary">
                Read the safety guide
                <ArrowRight size={16} aria-hidden />
              </Link>
              <Link to="/legal/guidelines" className="btn btn-ghost safety-ghost">
                Community guidelines
              </Link>
            </div>
          </div>
          <ul className="safety-points">
            <li>
              <span className="safety-point-icon">
                <Heart size={18} aria-hidden />
              </span>
              <div>
                <strong>Adults only</strong>
                <p>
                  You confirm you are 18+ and accept the house rules before your
                  first chat.
                </p>
              </div>
            </li>
            <li>
              <span className="safety-point-icon">
                <DoorOpen size={18} aria-hidden />
              </span>
              <div>
                <strong>You hold the exit</strong>
                <p>
                  End, report or block. A report ends the conversation
                  immediately, and a block stops you ever matching again.
                </p>
              </div>
            </li>
            <li>
              <span className="safety-point-icon">
                <Lock size={18} aria-hidden />
              </span>
              <div>
                <strong>Less data by design</strong>
                <p>
                  No email, photos or socials. Messages exist to resume a chat,
                  then disappear 30 days after it ends.
                </p>
              </div>
            </li>
          </ul>
          <span className="sticker safety-sticker">
            <MessageCircle size={13} aria-hidden /> Not surveillance. Care.
          </span>
        </div>
      </section>

      <section className="section container">
        <div className="prompt-split">
          <div className="prompt-copy">
            <span className="eyebrow">
              <MessageCircle size={13} aria-hidden />
              Breaking the ice
            </span>
            <h2>The first message is the hardest part.</h2>
            <p>
              “Hi” is a perfectly good start — but if your mind goes blank, steal
              one of these. Nobody is keeping score.
            </p>
            <Link to="/chat" className="btn btn-primary">
              Get a stranger
              <ArrowUpRight size={16} aria-hidden />
            </Link>
            <span className="prompt-footnote mono">
              Prefer silence? That's fine too. It's a chat, not a performance.
            </span>
          </div>
          <div className="prompt-stack">
            {STARTER_PROMPTS.map((prompt, index) => (
              <Link
                to={`/chat?prompt=${encodeURIComponent(prompt)}`}
                className={`prompt-idea prompt-tint-${index + 1}`}
                key={prompt}
              >
                <Quote size={18} aria-hidden />
                <span>{prompt}</span>
                <ArrowUpRight size={15} aria-hidden />
              </Link>
            ))}
            <div className="prompt-note">
              <Heart size={14} aria-hidden />
              <span>Useful anywhere, not just here.</span>
            </div>
          </div>
        </div>
      </section>

      <section className="section container">
        <div className="faq-layout">
          <div className="section-head faq-head">
            <span className="eyebrow">
              <Sparkles size={13} aria-hidden />
              Fair questions
            </span>
            <h2>Fine print, without the fine print.</h2>
            <p>
              The full policies live in the footer. These are the short answers
              people actually ask for.
            </p>
          </div>
          <div className="faq-list">
            {FAQ.map((item) => (
              <details className="faq-item" key={item.question}>
                <summary>
                  <span>{item.question}</span>
                  <i aria-hidden>+</i>
                </summary>
                <p>{item.answer}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      <section className="container cta-final">
        <div className="cta-panel">
          <span className="cta-orbit cta-orbit-one" aria-hidden />
          <span className="cta-orbit cta-orbit-two" aria-hidden />
          <span className="sticker cta-sticker">
            <Sparkles size={13} aria-hidden /> 18+ · free · no account
          </span>
          <h2>
            There is someone on the
            <br />
            other side of this button.
          </h2>
          <p>
            No bio. No audition. Just a stranger and a first message. You can
            end it whenever you like.
          </p>
          <Link to="/chat" className="btn btn-ink btn-lg">
            Meet a stranger
            <ArrowUpRight size={18} aria-hidden />
          </Link>
          <span className="cta-note mono">
            No sign-up · One conversation at a time
          </span>
        </div>
      </section>
    </main>
  );
}
