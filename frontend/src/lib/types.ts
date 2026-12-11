export type ThemeId = "classic" | "christmas" | "midnight";

export interface LegalHighlight {
  icon: string;
  title: string;
  body: string;
}

export interface LegalSection {
  heading: string;
  paragraphs: string[];
  bullets: string[];
}

export interface LegalDocument {
  slug: string;
  title: string;
  summary: string;
  version: string;
  requires_consent: boolean;
  effective_at: string;
  published_at: string;
  highlights: LegalHighlight[];
  sections: LegalSection[];
}

export interface LegalBundle {
  documents: LegalDocument[];
  required: string[];
  server_time: string;
}

export interface Acceptance {
  slug: string;
  version: string;
}

export interface VibeView {
  interests: string[];
  intent: string | null;
  mood: string | null;
}

export interface VibeInterestOption {
  slug: string;
  label: string;
}

export interface VibeOption {
  value: string;
  label: string;
}

export interface VibeCatalog {
  interests: VibeInterestOption[];
  intents: VibeOption[];
  moods: VibeOption[];
  genders: VibeOption[];
  looking_for: VibeOption[];
  safe_lane_genders: string[];
}

export interface MatchPreferences {
  gender: string | null;
  looking_for: string[];
  open_to_fallback: boolean;
  safe_lane: boolean;
}

export interface PartnerView {
  display_name: string;
  online: boolean;
  vibe?: VibeView;
}

export interface ActiveMatch {
  match_id: string;
  started_at: string;
  partner: PartnerView;
}

export interface SessionView {
  display_name: string;
  created_at: string;
  expires_at: string;
  consent_current: boolean;
  missing_consents: string[];
  vibe?: VibeView;
  preferences?: MatchPreferences;
}

export interface SessionMe {
  session: SessionView;
  active_match: ActiveMatch | null;
}

export interface PublicStats {
  online_count: number;
  queued_count: number;
  matches_today: number;
  server_time: string;
}

export type IcebreakerTone = "cozy" | "playful" | "deep";

export interface IcebreakerPrompt {
  id: string;
  tone: IcebreakerTone;
  text: string;
}

export interface IcebreakerDeck {
  tone: IcebreakerTone;
  prompts: IcebreakerPrompt[];
  server_time: string;
}

export interface SessionCreateInput {
  display_name: string;
  age_confirmed: boolean;
  guidelines_accepted: boolean;
  accepted: Acceptance[];
  interests?: string[];
  intent?: string;
  mood?: string;
  gender?: string | null;
  looking_for?: string[];
  open_to_fallback?: boolean;
  safe_lane?: boolean;
}

export interface Envelope<T = Record<string, unknown>> {
  type: string;
  seq: number;
  payload: T;
}

export interface ApiMessage {
  message_id?: number;
  seq: number;
  client_msg_id?: string;
  sender: "you" | "stranger";
  body: string;
  ts: string;
}

export interface MatchContext {
  summary?: string | null;
}

export interface MatchPayload {
  match_id: string;
  started_at: string;
  partner: PartnerView;
  context?: MatchContext | null;
  messages: ApiMessage[];
}

export interface QueueJoinedPayload {
  position: number;
  queued_at: string;
  online_count: number;
}

export interface ErrorPayload {
  code: string;
  message: string;
  retryable: boolean;
  for_seq?: number;
  retry_after_ms?: number;
  details?: Record<string, unknown>;
}

export type EndReason =
  | "left"
  | "partner_lost"
  | "reported"
  | "blocked"
  | "timeout"
  | "shutdown";

export interface EndedPayload {
  reason: EndReason;
  by: "you" | "stranger" | "system";
  ended_at: string;
}

export type ConnectionState =
  | "idle"
  | "connecting"
  | "open"
  | "reconnecting"
  | "offline"
  | "replaced"
  | "invalid"
  | "closed";

export interface ChatMatch {
  matchId: string;
  startedAt: string;
  partner: PartnerView;
  summary?: string;
}

export interface ChatMessage {
  key: string;
  clientMsgId?: string;
  seq?: number;
  sender: "you" | "stranger";
  body: string;
  ts: string;
  pending?: boolean;
  failed?: boolean;
}

export interface QueueState {
  position: number;
  queuedAt: string;
  onlineCount: number;
}

export interface EndedState {
  reason: EndReason;
  by: "you" | "stranger" | "system";
  at: string;
  partnerName?: string;
}

export interface ChatError {
  code: string;
  message: string;
  retryable: boolean;
  retryAfterMs?: number;
}

export type ReportCategory =
  | "harassment"
  | "hate"
  | "sexual"
  | "spam"
  | "scam"
  | "self_harm"
  | "other";
