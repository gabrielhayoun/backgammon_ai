import { type SyntheticEvent, useId, useState } from "react";

import { describeApiError, type MatchId, toApiError } from "../../shared/api";
import {
  DEFAULT_CHOICE,
  type NewGameChoice,
  type Opponent,
  type Scoring,
  toCreateMatchRequest,
} from "./new-game";
import { useStartMatch } from "./use-start-match";

/** Props of {@link NewGameForm}. */
export interface NewGameFormProps {
  /** Called with the new match's id once the server has created it. */
  readonly onStarted: (matchId: MatchId) => void;
}

const FIELDSET = "grid gap-2 rounded-xl border border-ui-border px-4 pt-1 pb-3";
const LEGEND = "px-1 font-semibold";
const OPTION = "flex items-center gap-2";
const CONTROL =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";
const NUMBER_INPUT = [
  "w-20 rounded-md border border-ui-accent bg-ui-surface px-2 py-1 text-ui-text",
  "disabled:opacity-60",
  CONTROL,
].join(" ");

/**
 * The new-game form (BG-26): who to play (the Random bot, or two players on this
 * device) and how to score (a match to 1 to 64 points, or a money game with the
 * optional Jacoby rule). **Start the game** creates the guest session on first use, then
 * the match, and reports the match's id; the form checks the length itself, and shows
 * the server's refusal in an alert.
 */
export function NewGameForm({ onStarted }: NewGameFormProps) {
  const [choice, setChoice] = useState<NewGameChoice>(DEFAULT_CHOICE);
  const [invalid, setInvalid] = useState<string | null>(null);
  const start = useStartMatch();
  const alertId = useId();

  const choose = (change: Partial<NewGameChoice>): void => {
    setChoice((current) => ({ ...current, ...change }));
  };

  const handleSubmit = (event: SyntheticEvent<HTMLFormElement>): void => {
    event.preventDefault();
    const result = toCreateMatchRequest(choice);
    if (!result.ok) {
      setInvalid(result.error);
      return;
    }
    setInvalid(null);
    start.mutate(result.request, {
      onSuccess: (snapshot) => {
        onStarted(snapshot.matchId);
      },
    });
  };

  const failure =
    invalid ??
    (start.error === null ? null : describeApiError(toApiError(start.error)));

  return (
    <form
      aria-label="New game"
      noValidate
      className="grid gap-4"
      onSubmit={handleSubmit}
    >
      <fieldset className={FIELDSET}>
        <legend className={LEGEND}>Opponent</legend>
        <OpponentOption
          value="random"
          label="The Random bot"
          choice={choice}
          onChoose={choose}
        />
        <OpponentOption
          value="hot_seat"
          label="Two players on this device (hot-seat)"
          choice={choice}
          onChoose={choose}
        />
      </fieldset>
      <fieldset className={FIELDSET}>
        <legend className={LEGEND}>Scoring</legend>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <ScoringOption
            value="match"
            label="A match"
            choice={choice}
            onChoose={choose}
          />
          <label className={OPTION}>
            Points to win
            <input
              type="number"
              inputMode="numeric"
              min={1}
              max={64}
              step={1}
              value={choice.length}
              disabled={choice.format !== "match"}
              aria-invalid={invalid === null ? undefined : true}
              aria-describedby={invalid === null ? undefined : alertId}
              className={NUMBER_INPUT}
              onChange={(event) => {
                choose({ length: event.target.value });
              }}
            />
          </label>
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <ScoringOption
            value="money"
            label="A money game"
            choice={choice}
            onChoose={choose}
          />
          <label className={OPTION}>
            <input
              type="checkbox"
              checked={choice.jacoby}
              disabled={choice.format !== "money"}
              className={CONTROL}
              onChange={(event) => {
                choose({ jacoby: event.target.checked });
              }}
            />
            Jacoby rule: gammons count only after a double
          </label>
        </div>
      </fieldset>
      {failure === null ? null : (
        <p
          id={alertId}
          role="alert"
          className="rounded-md border border-ui-accent px-3 py-2 font-semibold"
        >
          {failure}
        </p>
      )}
      <button
        type="submit"
        disabled={start.isPending}
        className={`justify-self-start rounded-md bg-ui-accent px-5 py-2 font-semibold text-ui-on-accent disabled:opacity-60 ${CONTROL}`}
      >
        {start.isPending ? "Starting…" : "Start the game"}
      </button>
    </form>
  );
}

interface OptionProps<V> {
  readonly value: V;
  readonly label: string;
  readonly choice: NewGameChoice;
  readonly onChoose: (change: Partial<NewGameChoice>) => void;
}

function OpponentOption({ value, label, choice, onChoose }: OptionProps<Opponent>) {
  return (
    <label className={OPTION}>
      <input
        type="radio"
        name="opponent"
        value={value}
        checked={choice.opponent === value}
        className={CONTROL}
        onChange={() => {
          onChoose({ opponent: value });
        }}
      />
      {label}
    </label>
  );
}

function ScoringOption({ value, label, choice, onChoose }: OptionProps<Scoring>) {
  return (
    <label className={OPTION}>
      <input
        type="radio"
        name="format"
        value={value}
        checked={choice.format === value}
        className={CONTROL}
        onChange={() => {
          onChoose({ format: value });
        }}
      />
      {label}
    </label>
  );
}
