import { formatCount } from "../lib/format";
import type { PublicStats } from "../lib/types";

export function StatsRow({
  stats,
  variant = "bar",
}: {
  stats: PublicStats | null;
  variant?: "bar" | "chips";
}) {
  const items = [
    { label: "Online now", value: stats ? formatCount(stats.online_count) : "—" },
    {
      label: "Looking for a stranger",
      value: stats ? formatCount(stats.queued_count) : "—",
    },
    {
      label: "Chats started today",
      value: stats ? formatCount(stats.matches_today) : "—",
    },
  ];

  return (
    <dl className={`stats-row stats-row-${variant}`} aria-label="Chatter activity">
      {items.map((item) => (
        <div className="stats-item" key={item.label}>
          <dt>{item.label}</dt>
          <dd>{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
