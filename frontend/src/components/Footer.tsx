import { ArrowUpRight, Heart } from "lucide-react";
import { Link } from "react-router-dom";
import { Logo } from "./Logo";

export function Footer() {
  return (
    <footer className="site-footer">
      <div className="container footer-grid">
        <div className="footer-brand">
          <Logo />
          <p>
            Anonymous one-to-one chat for adults. No account, no photos, no
            profile — just a conversation with a stranger. Messages are deleted
            30 days after a chat ends.
          </p>
          <span className="footer-stamp" aria-label="Adults only, 18 plus">
            18+
          </span>
        </div>

        <div className="footer-column">
          <h2>The place</h2>
          <Link to="/#how-it-works">How it works</Link>
          <Link to="/#safety">Safety</Link>
          <Link to="/chat?start=1">
            Start a chat <ArrowUpRight size={13} aria-hidden />
          </Link>
        </div>

        <div className="footer-column">
          <h2>The fine print</h2>
          <Link to="/legal/terms">Terms of Use</Link>
          <Link to="/legal/privacy">Privacy Policy</Link>
          <Link to="/legal/guidelines">Community Guidelines</Link>
          <Link to="/legal/safety">Safety Guide</Link>
        </div>

        <div className="footer-column footer-care">
          <h2>Care, not surveillance</h2>
          <p>
            Chatter is not an emergency service. If someone is in immediate
            danger, contact your local emergency number.
          </p>
          <p className="footer-note">
            <Heart size={13} aria-hidden /> Built for kind strangers.
          </p>
        </div>
      </div>
      <div className="container footer-bottom">
        <span>© {new Date().getFullYear()} Chatter</span>
        <span className="footer-dot" aria-hidden />
        <span>Policies are versioned in the database.</span>
        <span className="footer-dot" aria-hidden />
        <span>Made for people, not profiles.</span>
      </div>
    </footer>
  );
}
