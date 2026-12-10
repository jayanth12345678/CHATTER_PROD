import {
  Ban,
  CalendarDays,
  EyeOff,
  Flag,
  HeartHandshake,
  Lock,
  MessageCircle,
  ShieldCheck,
  Sparkles,
  Users,
  type LucideIcon,
} from "lucide-react";

const ICONS: Record<string, LucideIcon> = {
  ban: Ban,
  calendar: CalendarDays,
  eye: EyeOff,
  flag: Flag,
  heart: HeartHandshake,
  lock: Lock,
  message: MessageCircle,
  shield: ShieldCheck,
  sparkles: Sparkles,
  users: Users,
};

export function DocIcon({
  name,
  size = 20,
}: {
  name: string;
  size?: number;
}) {
  const Icon = ICONS[name] ?? Sparkles;
  return <Icon size={size} aria-hidden />;
}
