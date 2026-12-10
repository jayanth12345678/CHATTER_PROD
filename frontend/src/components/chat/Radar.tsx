import { MessageCircle } from "lucide-react";

export function Radar({ active = false }: { active?: boolean }) {
  return (
    <div
      className={`radar${active ? " is-active" : ""}`}
      aria-hidden="true"
    >
      <span className="radar-ring radar-ring-1" />
      <span className="radar-ring radar-ring-2" />
      <span className="radar-ring radar-ring-3" />
      <span className="radar-blip radar-blip-1" />
      <span className="radar-blip radar-blip-2" />
      <span className="radar-blip radar-blip-3" />
      <span className="radar-core">
        <MessageCircle size={28} />
      </span>
    </div>
  );
}
