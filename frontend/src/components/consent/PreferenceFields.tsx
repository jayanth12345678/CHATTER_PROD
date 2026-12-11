import { Check, Lock, ShieldCheck } from "lucide-react";
import type { MatchPreferences, VibeCatalog } from "../../lib/types";

export function PreferenceFields({
  catalog,
  value,
  onChange,
  compact = false,
  idPrefix = "pref",
}: {
  catalog: VibeCatalog;
  value: MatchPreferences;
  onChange: (next: MatchPreferences) => void;
  compact?: boolean;
  idPrefix?: string;
}) {
  const safeLaneGenders = new Set(catalog.safe_lane_genders);
  const safeLaneEligible =
    value.gender !== null && safeLaneGenders.has(value.gender);

  const setGender = (gender: string | null) => {
    const eligible = gender !== null && safeLaneGenders.has(gender);
    onChange({
      ...value,
      gender,
      safe_lane: eligible ? value.safe_lane : false,
    });
  };

  const toggleLookingFor = (slug: string) => {
    const active = value.looking_for.includes(slug);
    const looking_for = active
      ? value.looking_for.filter((item) => item !== slug)
      : [...value.looking_for, slug].slice(0, 3);
    onChange({ ...value, looking_for });
  };

  return (
    <div className={`pref-fields${compact ? " is-compact" : ""}`}>
      <fieldset className="vibe-group">
        <legend>
          I am
          <span className="mono">Private</span>
        </legend>
        <div className="vibe-chips">
          {catalog.genders.map((option) => {
            const active = value.gender === option.value;
            return (
              <button
                key={option.value}
                type="button"
                className={`vibe-chip${active ? " is-active" : ""}`}
                aria-pressed={active}
                onClick={() => setGender(option.value)}
              >
                {active ? <Check size={12} aria-hidden /> : null}
                {option.label}
              </button>
            );
          })}
          <button
            type="button"
            className={`vibe-chip${value.gender === null ? " is-active" : ""}`}
            aria-pressed={value.gender === null}
            onClick={() => setGender(null)}
          >
            {value.gender === null ? <Check size={12} aria-hidden /> : null}
            Prefer not to say
          </button>
        </div>
        <p className="pref-note">
          <Lock size={11} aria-hidden />
          Used only to decide who you meet. Never shown to your stranger.
        </p>
      </fieldset>

      <fieldset className="vibe-group">
        <legend>
          Open to meeting
          <span className="mono">
            {value.looking_for.length === 0
              ? "Everyone"
              : `${value.looking_for.length} chosen`}
          </span>
        </legend>
        <div className="vibe-chips">
          <button
            type="button"
            className={`vibe-chip${
              value.looking_for.length === 0 ? " is-active" : ""
            }`}
            aria-pressed={value.looking_for.length === 0}
            onClick={() => onChange({ ...value, looking_for: [] })}
          >
            {value.looking_for.length === 0 ? (
              <Check size={12} aria-hidden />
            ) : null}
            Everyone
          </button>
          {catalog.looking_for.map((option) => {
            const active = value.looking_for.includes(option.value);
            return (
              <button
                key={option.value}
                type="button"
                className={`vibe-chip${active ? " is-active" : ""}`}
                aria-pressed={active}
                onClick={() => toggleLookingFor(option.value)}
              >
                {active ? <Check size={12} aria-hidden /> : null}
                {option.label}
              </button>
            );
          })}
        </div>
      </fieldset>

      <div className="pref-checks">
        <label className="check" htmlFor={`${idPrefix}-fallback`}>
          <input
            id={`${idPrefix}-fallback`}
            type="checkbox"
            checked={value.open_to_fallback}
            onChange={(event) =>
              onChange({ ...value, open_to_fallback: event.target.checked })
            }
          />
          <span className="check-text">
            <strong>Widen my matches if no one fits quickly.</strong>
            <span>
              If nobody matches your preference in a short window, people
              outside it can join too. Your own filters still apply.
            </span>
          </span>
        </label>

        {safeLaneEligible ? (
          <label className="check" htmlFor={`${idPrefix}-safe-lane`}>
            <input
              id={`${idPrefix}-safe-lane`}
              type="checkbox"
              checked={value.safe_lane}
              onChange={(event) =>
                onChange({ ...value, safe_lane: event.target.checked })
              }
            />
            <span className="check-text">
              <strong>
                <ShieldCheck size={12} aria-hidden />
                Turn on Safe Lane.
              </strong>
              <span>
                A small queue head start and extra checks before matching. It
                never appears as a badge.
              </span>
            </span>
          </label>
        ) : null}
      </div>
    </div>
  );
}
