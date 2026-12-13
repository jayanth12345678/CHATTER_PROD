import {
  ArrowUpRight,
  Flag,
  Grid3x3,
  Heart,
  Layers2,
  ListChecks,
  Paintbrush,
  Pencil,
  Sparkles,
} from "lucide-react";
import { useEffect, useState } from "react";
import type { GameType, GameView } from "../../lib/types";
import { Modal } from "../Modal";

type GameCategory = "talk" | "play";
type GameTone = "yellow" | "mint" | "sky" | "lilac" | "rose";

interface GameChoice {
  type: GameType;
  title: string;
  blurb: string;
  tag: string;
  category: GameCategory;
  tone: GameTone;
  icon: typeof Flag;
}

/**
 * The catalogue is intentionally order-first and copy-light: the chat menu
 * should never become a wall of eight game names. Two categories keep the
 * distinction between "talk to each other" and "play a board" obvious.
 */
const GAMES: GameChoice[] = [
  {
    type: "truth_or_dare",
    title: "Truth or Dare",
    blurb: "One gives, one takes. The lead swaps every round.",
    tag: "6 rounds",
    category: "talk",
    tone: "yellow",
    icon: Sparkles,
  },
  {
    type: "red_green_flag",
    title: "Red Flag / Green Flag",
    blurb: "Same statements, private calls, one shared verdict.",
    tag: "Quick",
    category: "talk",
    tone: "rose",
    icon: Flag,
  },
  {
    type: "never_have_i_ever",
    title: "Never Have I Ever",
    blurb: "Answer privately, then compare notes together.",
    tag: "No winner",
    category: "talk",
    tone: "sky",
    icon: Heart,
  },
  {
    type: "two_lies",
    title: "One Truth, Two Lies",
    blurb: "Write two lies and a truth. Guess theirs.",
    tag: "5 rounds",
    category: "talk",
    tone: "lilac",
    icon: ListChecks,
  },
  {
    type: "connect4",
    title: "Connect 4",
    blurb: "Four in a row. Quietly competitive.",
    tag: "Board",
    category: "play",
    tone: "mint",
    icon: Grid3x3,
  },
  {
    type: "tic_tac_toe",
    title: "Tic Tac Toe",
    blurb: "Nine squares, one line, no mercy.",
    tag: "Fast",
    category: "play",
    tone: "sky",
    icon: Pencil,
  },
  {
    type: "uno",
    title: "UNO",
    blurb: "Colour, number, chaos. Draw two and pass it on.",
    tag: "Cards",
    category: "play",
    tone: "yellow",
    icon: Layers2,
  },
  {
    type: "guess_the_drawing",
    title: "Guess the Drawing",
    blurb: "One draws, one guesses. The paper is yours.",
    tag: "Draw",
    category: "play",
    tone: "lilac",
    icon: Paintbrush,
  },
];

const CATEGORY_LABELS: Record<GameCategory, string> = {
  talk: "Talk",
  play: "Play",
};

function gameFor(type: GameType): GameChoice | undefined {
  return GAMES.find((game) => game.type === type);
}

function activeLabel(game: GameView): string {
  if (game.status === "invited") return "Invite pending";
  if (game.status === "active") return "In progress";
  if (
    game.status === "completed" ||
    game.status === "won" ||
    game.status === "draw"
  ) {
    return "Finished";
  }
  return "Closed";
}

export function GameLibrary({
  open,
  partnerName,
  activeGame,
  onClose,
  onOpenActive,
  onPick,
}: {
  open: boolean;
  partnerName: string;
  activeGame: GameView | null;
  onClose: () => void;
  onOpenActive: () => void;
  onPick: (game: GameType) => void;
}) {
  const [category, setCategory] = useState<"all" | GameCategory>("all");
  const activeMeta = activeGame ? gameFor(activeGame.game) : undefined;
  const ActiveIcon = activeMeta?.icon;
  const activeOpenable = Boolean(
    activeGame &&
      (activeGame.status === "invited" || activeGame.status === "active"),
  );

  useEffect(() => {
    // Each visit starts with the whole shelf. Someone reopening the sheet to
    // find a different game should not have to remember the last filter.
    if (open) setCategory("all");
  }, [open]);

  const visible =
    category === "all"
      ? GAMES
      : GAMES.filter((game) => game.category === category);

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Pick a game"
      eyebrow="In this chat"
      size="lg"
    >
      <div className="game-library">
        <p className="game-library-lede">
          Something to do together when the conversation needs a nudge. Both of
          you opt in, and only one game runs at a time.
        </p>

        {activeGame && activeMeta && ActiveIcon ? (
          <div className="game-library-active" role="status">
            <span className={`game-card-icon tone-${activeMeta.tone}`} aria-hidden>
              <ActiveIcon size={18} />
            </span>
            <div className="game-library-active-copy">
              <span className="mono">Already open</span>
              <strong>{activeMeta.title}</strong>
              <span>{activeLabel(activeGame)} · with {partnerName}</span>
            </div>
            {activeOpenable ? (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={onOpenActive}
              >
                Open {activeMeta.title}
                <ArrowUpRight size={14} aria-hidden />
              </button>
            ) : null}
          </div>
        ) : null}

        <div className="game-library-tabs" role="group" aria-label="Game categories">
          <button
            type="button"
            className={`game-library-tab${category === "all" ? " is-active" : ""}`}
            aria-pressed={category === "all"}
            onClick={() => setCategory("all")}
          >
            All <b>{GAMES.length}</b>
          </button>
          {(["talk", "play"] as const).map((option) => {
            const count = GAMES.filter((game) => game.category === option).length;
            return (
              <button
                key={option}
                type="button"
                className={`game-library-tab${
                  category === option ? " is-active" : ""
                }`}
                aria-pressed={category === option}
                onClick={() => setCategory(option)}
              >
                {CATEGORY_LABELS[option]} <b>{count}</b>
              </button>
            );
          })}
        </div>

        <ul className="game-library-list">
          {visible.map((game) => {
            const Icon = game.icon;
            const locked = Boolean(activeGame);
            return (
              <li key={game.type}>
                <button
                  type="button"
                  className="game-card"
                  disabled={locked}
                  title={
                    locked
                      ? "Finish or leave the open game before starting another."
                      : undefined
                  }
                  onClick={() => onPick(game.type)}
                >
                  <span className={`game-card-icon tone-${game.tone}`} aria-hidden>
                    <Icon size={18} />
                  </span>
                  <span className="game-card-copy">
                    <span className="game-card-title">
                      <strong>{game.title}</strong>
                      <span className="game-card-tag">{game.tag}</span>
                    </span>
                    <span className="game-card-blurb">{game.blurb}</span>
                  </span>
                  <ArrowUpRight className="game-card-arrow" size={15} aria-hidden />
                </button>
              </li>
            );
          })}
        </ul>

        {activeGame ? (
          <p className="game-library-note">
            Finish or leave the open game before starting another. Report and
            block stay in the chat menu.
          </p>
        ) : (
          <p className="game-library-note">
            Report and block stay in the chat menu. Games are optional and never
            affect your Spark.
          </p>
        )}
      </div>
    </Modal>
  );
}
