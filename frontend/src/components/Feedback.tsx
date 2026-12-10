import { MessageCircle } from "lucide-react";
import type { ReactNode } from "react";

export function PageLoader({ label = "Opening Chatter" }: { label?: string }) {
  return (
    <div className="page-loader" role="status">
      <div className="loader-stack">
        <div className="loader-orbit" aria-hidden>
          <span>
            <MessageCircle size={22} />
          </span>
        </div>
        <p>{label}</p>
      </div>
    </div>
  );
}

export function ErrorPanel({
  title,
  body,
  action,
}: {
  title: string;
  body: string;
  action?: ReactNode;
}) {
  return (
    <div className="container">
      <div className="error-panel" role="alert">
        <span className="eyebrow">A small hiccup</span>
        <h1>{title}</h1>
        <p>{body}</p>
        {action}
      </div>
    </div>
  );
}
