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
  stamps: VibeOption[];
  genders: VibeOption[];
  looking_for: VibeOption[];
  safe_lane_genders: string[];
}

export interface StampView {
  tag: string;
  label: string;
  count: number;
}

export interface SparkView {
  match_id: string;
  partner_name: string;
  created_at: string;
  expires_at: string;
  connection_state?: SparkConnectionState;
  connection_id?: string | null;
}

export type SparkConnectionState = "open" | "keeping" | "connected";

export interface SavedConnection {
  id: string;
  partner_name: string;
  created_at: string;
  streak_days: number;
  streak_today: boolean;
  online: boolean;
}

export interface ConnectionKeepResult {
  state: SparkConnectionState;
  connection_id?: string | null;
  message?: string | null;
}

export interface SparkNotice {
  matchId: string;
  partnerName?: string;
  expiresAt: string;
  connectionState?: SparkConnectionState;
  connectionId?: string | null;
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
  stamps?: StampView[];
  stamp_count?: number;
}

export interface SessionMe {
  session: SessionView;
  active_match: ActiveMatch | null;
  spark?: SparkView | null;
  connections?: SavedConnection[];
}

export interface PublicStats {
  online_count: number;
  queued_count: number;
  matches_today: number;
  server_time: string;
}

export interface FeatureFlags {
  chat: boolean;
  matching: boolean;
  connections: boolean;
  games: boolean;
}

export interface PublicConfig {
  features: FeatureFlags;
  turnstile_required: boolean;
  turnstile_site_key?: string | null;
  legal_version: string;
  server_time: string;
}

export type GameType =
  | "connect4"
  | "tic_tac_toe"
  | "truth_or_dare"
  | "red_green_flag"
  | "two_lies"
  | "never_have_i_ever"
  | "guess_the_drawing"
  | "uno";

export type GameStatus =
  | "invited"
  | "active"
  | "won"
  | "draw"
  | "completed"
  | "declined"
  | "abandoned";

export type TodTone = "cozy" | "playful" | "bold";
export type TodFormat = "custom" | "curated";
export type TodMode = "truth" | "dare";
export type TodPhase =
  | "mode_vote"
  | "choosing"
  | "giving"
  | "answering"
  | "complete";
export type TodHistoryStatus = "answered" | "passed" | "timeout";
export type TodModeReason = "agreed" | "first_vote" | "only_vote" | "default";

export interface TodOption {
  id: string;
  mode: TodMode;
  text: string;
}

export interface TodPrompt {
  id: string;
  mode: TodMode;
  text: string;
  source: "deck" | "custom";
}

export interface TodVote {
  session_id: string;
  format: TodFormat;
}

export interface TodHistory {
  round: number;
  mode: TodMode | null;
  prompt_text: string | null;
  prompt_source: "deck" | "custom" | null;
  answer_text: string | null;
  status: TodHistoryStatus;
  giver_session_id: string | null;
  taker_session_id: string | null;
}

export interface TruthOrDareView {
  tone: TodTone;
  round: number;
  max_rounds: number;
  phase: TodPhase;
  format: TodFormat | null;
  votes: TodVote[];
  mode_reason: TodModeReason | null;
  giver_session_id: string | null;
  taker_session_id: string | null;
  round_mode: TodMode | null;
  options: TodOption[];
  prompt: TodPrompt | null;
  history: TodHistory[];
  completed_rounds: number;
  passes: number;
}

export type RgfChoice = "red" | "green";
export type RgfPhase = "voting" | "complete";
export type RgfResult = "matched" | "different" | "missed";

export interface RedGreenFlagStatement {
  id: string;
  text: string;
}

export interface RedGreenFlagView {
  round: number;
  max_rounds: number;
  phase: RgfPhase;
  statement: RedGreenFlagStatement | null;
  answered_session_ids: string[];
  counted_rounds: number;
  matched_rounds: number;
  match_percentage: number | null;
  results: RgfResult[];
}

export type TwoLiesPhase = "writing" | "guessing" | "reveal" | "complete";
export type TwoLiesRoundStatus = "scored" | "missed";

export interface TwoLiesTopic {
  id: string;
  text: string;
}

export interface TwoLiesStatement {
  id: string;
  text: string;
}

export interface TwoLiesSet {
  author_session_id: string;
  statements: TwoLiesStatement[];
  truth_id: string | null;
}

export interface TwoLiesGuess {
  session_id: string;
  statement_id: string;
  correct: boolean;
}

export interface TwoLiesRound {
  round: number;
  host_correct: boolean;
  guest_correct: boolean;
  status: TwoLiesRoundStatus;
}

export interface TwoLiesView {
  round: number;
  max_rounds: number;
  phase: TwoLiesPhase;
  topic: TwoLiesTopic | null;
  submitted_session_ids: string[];
  sets: TwoLiesSet[];
  guessed_session_ids: string[];
  guesses: TwoLiesGuess[];
  host_score: number;
  guest_score: number;
  history: TwoLiesRound[];
}

export type NhieAnswer = "have" | "never";
export type NhiePhase = "answering" | "reveal" | "complete";
export type NhieResult = "both_have" | "one_has" | "both_never" | "missed";

export interface NhiePrompt {
  id: string;
  tone: TodTone;
  text: string;
}

export interface NhieAnswerEntry {
  session_id: string;
  answer: NhieAnswer;
}

export interface NhieRound {
  round: number;
  result: NhieResult;
}

export interface NeverHaveIEverView {
  tone: TodTone;
  round: number;
  max_rounds: number;
  phase: NhiePhase;
  prompt: NhiePrompt | null;
  answered_session_ids: string[];
  answers: NhieAnswerEntry[];
  result: NhieResult | null;
  both_have_rounds: number;
  one_has_rounds: number;
  both_never_rounds: number;
  missed_rounds: number;
  history: NhieRound[];
}

export type DoodlePhase = "drawing" | "reveal" | "complete";
export type DoodleTool = "pen" | "eraser";
export type DoodleRevealReason = "guessed" | "missed" | "skipped";

export interface DoodleStroke {
  id: number;
  color: string;
  width: number;
  tool: DoodleTool;
  points: [number, number][];
}

export interface DoodleGuess {
  session_id: string;
  text: string;
  correct: boolean;
}

export interface DoodleRound {
  round: number;
  result: "guessed" | "missed";
  artist_session_id: string;
  guessed_by_session_id: string | null;
  points: number;
  guesses: number;
  seconds: number;
}

export interface GuessTheDrawingView {
  round: number;
  max_rounds: number;
  phase: DoodlePhase;
  artist_session_id: string;
  guesser_session_id: string;
  category: string | null;
  word: string | null;
  word_length: number;
  hint: string;
  strokes: DoodleStroke[];
  guesses: DoodleGuess[];
  host_score: number;
  guest_score: number;
  reveal_reason: DoodleRevealReason | null;
  guessed_by_session_id: string | null;
  round_points: number;
  history: DoodleRound[];
}

export interface DoodleStrokeInput {
  stroke_id: number;
  color: string;
  width: number;
  tool: DoodleTool;
  points: [number, number][];
}

export interface DoodleLiveEvent {
  game_id: string;
  round: number;
  stroke_id: number;
  seq: number;
  color: string;
  width: number;
  tool: DoodleTool;
  points: [number, number][];
  author_session_id: string;
}

export interface DoodleStrokeEvent {
  game_id: string;
  round: number;
  stroke_id: number;
  color: string;
  width: number;
  tool: DoodleTool;
  points: [number, number][];
  author_session_id: string;
}

export interface DoodleUndoEvent {
  game_id: string;
  round: number;
  stroke_id: number;
}

export interface DoodleClearEvent {
  game_id: string;
  round: number;
}

export interface DoodleWordEvent {
  game_id: string;
  round: number;
  word: string;
  category: string;
}

export type UnoColor = "red" | "yellow" | "green" | "blue";
export type UnoMode = "basic" | "stacking";
export type UnoPhase = "mode_vote" | "playing" | "complete";
export type UnoKind =
  | "number"
  | "skip"
  | "reverse"
  | "draw_two"
  | "wild"
  | "wild_draw_four";
export type UnoEndReason = "won" | "timeout";
export type UnoHistoryKind =
  | "play"
  | "draw"
  | "draw_pass"
  | "take_draw"
  | "pass"
  | "timeout";

export interface UnoCard {
  id: string;
  color: UnoColor | null;
  kind: UnoKind;
  value: number | null;
}

export interface UnoVote {
  session_id: string;
  mode: UnoMode;
}

export interface UnoHistoryEntry {
  by: string;
  kind: UnoHistoryKind;
  card: UnoCard | null;
  color: UnoColor | null;
  pending_draw: number;
}

export interface UnoView {
  mode: UnoMode | null;
  phase: UnoPhase;
  votes: UnoVote[];
  mode_reason: "agreed" | "first_vote" | "only_vote" | "default" | null;
  hand: UnoCard[];
  hand_count: number;
  opponent_hand_count: number;
  top_card: UnoCard | null;
  active_color: UnoColor | null;
  draw_pile_count: number;
  discard_count: number;
  turn_session_id: string | null;
  pending_draw: number;
  pending_kind: "draw_two" | "wild_draw_four" | null;
  drawn_card_id: string | null;
  can_draw: boolean;
  can_pass: boolean;
  playable_card_ids: string[];
  winner_session_id: string | null;
  end_reason: UnoEndReason | null;
  cards_left: Record<string, number>;
  history: UnoHistoryEntry[];
}

export interface GameView {
  game_id: string;
  game: GameType;
  status: GameStatus;
  board: number[];
  moves: number;
  host_session_id: string;
  guest_session_id: string;
  turn_session_id: string | null;
  winner_session_id: string | null;
  turn_deadline_at: string | null;
  started_at: string | null;
  ended_at: string | null;
  truth_or_dare?: TruthOrDareView | null;
  red_green_flag?: RedGreenFlagView | null;
  two_lies?: TwoLiesView | null;
  never_have_i_ever?: NeverHaveIEverView | null;
  guess_the_drawing?: GuessTheDrawingView | null;
  uno?: UnoView | null;
}

export interface GameResultPayload extends GameView {
  reason: "finished" | "declined" | "left" | "timeout" | "expired" | "error";
}

export interface GameNudge {
  gameId: string;
  bySessionId: string;
  receivedAt: number;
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
  turnstile_token?: string;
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
  connection?: boolean;
}

export interface MatchPayload {
  match_id: string;
  started_at: string;
  partner: PartnerView;
  context?: MatchContext | null;
  messages: ApiMessage[];
  game?: GameView | null;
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
  match_id?: string;
  reason: EndReason;
  by: "you" | "stranger" | "system";
  ended_at: string;
  rating_eligible?: boolean;
  rating_reason?: string;
  from_connection?: boolean;
}

export type VibeVerdict = "would" | "unsure" | "no";

export interface RatedPayload {
  match_id: string;
  verdict: VibeVerdict;
  tags: string[];
  already_rated: boolean;
  spark?: {
    match_id: string;
    partner_name?: string | null;
    expires_at: string;
  } | null;
}

export interface SparkCreatedPayload {
  match_id: string;
  partner: { display_name: string };
  expires_at: string;
}

export interface ConnectionReadyPayload {
  connection_id: string;
  match_id?: string | null;
  partner: { display_name: string };
}

export interface RatingUiState {
  status: "idle" | "sending" | "sent" | "error";
  verdict?: VibeVerdict;
  tags: string[];
  alreadyRated?: boolean;
  message?: string;
}

export interface KeepUiState {
  status: "idle" | "sending" | "keeping" | "connected" | "error";
  matchId?: string;
  message?: string;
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
  connection?: boolean;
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
  matchId?: string;
  reason: EndReason;
  by: "you" | "stranger" | "system";
  at: string;
  partnerName?: string;
  ratingEligible?: boolean;
  ratingReason?: string;
  fromConnection?: boolean;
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
