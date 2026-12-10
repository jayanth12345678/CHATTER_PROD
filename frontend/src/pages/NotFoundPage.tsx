import {
  ArrowLeft,
  Compass,
  Home,
  MessageCircle,
  ShieldCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export function NotFoundPage() {
  useDocumentTitle("Page not found — Chatter");

  return (
    <main id="main" className="notfound-page">
      <div className="container notfound-inner">
        <div className="notfound-copy">
          <span className="eyebrow">
            <Compass size={13} aria-hidden />
            Wrong turn
          </span>
          <h1>
            <span className="notfound-code" aria-hidden>
              404
            </span>
            This corner of Chatter is empty.
          </h1>
          <p>
            The page you were looking for has ended, moved, or never existed.
            No harm done — strangers come and go here all the time.
          </p>
          <div className="notfound-actions">
            <Link to="/" className="btn btn-primary">
              <Home size={16} aria-hidden />
              Back home
            </Link>
            <Link to="/chat?start=1" className="btn btn-ghost">
              <MessageCircle size={16} aria-hidden />
              Meet a stranger
            </Link>
          </div>
          <div className="notfound-links">
            <span>
              <ShieldCheck size={12} aria-hidden />
              Looking for the rules?
            </span>
            <Link to="/legal/guidelines">Community Guidelines</Link>
            <Link to="/legal/safety">Safety Guide</Link>
            <Link to="/legal/privacy">Privacy Policy</Link>
          </div>
        </div>

        <div className="notfound-art" aria-hidden>
          <span className="notfound-art-code mono">LOST, NOT BROKEN</span>
          <div className="notfound-art-orbit notfound-art-orbit-1" />
          <div className="notfound-art-orbit notfound-art-orbit-2" />
          <div className="notfound-art-orbit notfound-art-orbit-3" />
          <span className="notfound-art-core">
            <Compass size={36} />
          </span>
          <span className="notfound-art-chip notfound-art-chip-1 mono">here?</span>
          <span className="notfound-art-chip notfound-art-chip-2 mono">not here</span>
          <span className="notfound-art-arrow">
            <ArrowLeft size={22} />
          </span>
        </div>
      </div>
    </main>
  );
}
