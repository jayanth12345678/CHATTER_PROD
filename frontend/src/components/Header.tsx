import { ArrowUpRight } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { Logo } from "./Logo";
import { ThemeSwitcher } from "./ThemeSwitcher";

export function Header() {
  const location = useLocation();
  const inChat = location.pathname.startsWith("/chat");
  const inLegal = location.pathname.startsWith("/legal");

  return (
    <header className={`site-header${inChat ? " is-app" : ""}`}>
      <div className="container header-inner">
        <Logo />
        {!inChat && (
          <nav className="header-nav" aria-label="Main navigation">
            <Link to="/#how-it-works" className={inLegal ? "" : "is-current"}>
              How it works
            </Link>
            <Link to="/legal/guidelines">Guidelines</Link>
            <Link to="/legal/safety">Safety</Link>
          </nav>
        )}
        <div className="header-actions">
          <ThemeSwitcher />
          {!inChat && (
            <Link to="/chat?start=1" className="btn btn-primary btn-sm header-cta">
              Start chatting
              <ArrowUpRight size={15} aria-hidden />
            </Link>
          )}
          {inChat && (
            <Link to="/" className="btn btn-ghost btn-sm header-home">
              Home
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
