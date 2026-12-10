import { Link } from "react-router-dom";

export function Logo({ to = "/" }: { to?: string }) {
  return (
    <Link to={to} className="brand" aria-label="Chatter home">
      <span className="brand-mark" aria-hidden>
        <svg viewBox="0 0 48 48" role="img">
          <path
            d="M9 13.5A5.5 5.5 0 0 1 14.5 8h19A5.5 5.5 0 0 1 39 13.5v11a5.5 5.5 0 0 1-5.5 5.5H23l-8 7v-7h-.5A5.5 5.5 0 0 1 9 24.5v-11Z"
            fill="currentColor"
          />
          <circle cx="19" cy="19" r="2.1" className="brand-eye" />
          <circle cx="29" cy="19" r="2.1" className="brand-eye" />
          <path
            d="M18.5 24c2 2.4 9 2.4 11 0"
            fill="none"
            strokeWidth="2.4"
            strokeLinecap="round"
            className="brand-smile"
          />
        </svg>
      </span>
      <span className="brand-word">Chatter</span>
      <span className="brand-badge">18+</span>
    </Link>
  );
}
