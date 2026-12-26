import { type SyntheticEvent, useId, useReducer, useState } from "react";

import { describeApiError, type MatchId, toApiError } from "../../shared/api";
import type { Preferences } from "../../shared/preferences";
import {
  BotPicker,
  ChoiceRow,
  HOT_SEAT_NOTE,
  ScoringFields,
  useBotCatalogue,
} from "../../shared/match-setup";
import {
  choiceFromPreferences,
  chosenOpponent,
  NO_OPPONENT_ERROR,
  type NewGameAction,
  newGameReducer,
  toCreateMatchRequest,
  toPreferences,
} from "./new-game";
import { useStartMatch } from "./use-start-match";

/** Props of {@link NewGameForm}. */
export interface NewGameFormProps {
  /** Called with the new match's id once the server has created it. */
  readonly onStarted: (matchId: MatchId) => void;
  /** Where the last opponent, difficulty and format are remembered (spec Q006). */
  readonly preferences: Preferences;
}

function isBotUnavailable(error: Error): boolean {
  const failure = toApiError(error).failure;
  return failure.kind === "refused" && failure.code === "BOT_UNAVAILABLE";
}

/**
 * The new-game form (BG-26, BG-68): who to play (a bot of the catalogue, at a level when
 * it has levels, or two players on this device) and how to score (a match to 1 to 64
 * points, or a money game with the optional Jacoby rule). **Start the game** creates the
 * guest session on first use, then the match, remembers the choice and reports the
 * match's id; the form checks the length itself, and shows the server's refusal in an
 * alert. A refusal because the bot is not available any more asks the catalogue again.
 *
 * The form owns what the guest chose (a reducer, TY715); the opponent in force is derived
 * from it and from the catalogue at every render, so a bot that is gone never reaches the
 * request.
 */
export function NewGameForm({ onStarted, preferences }: NewGameFormProps) {
  const [choice, dispatch] = useReducer(newGameReducer, preferences, (source) =>
    choiceFromPreferences(source.store.getState().newGame),
  );
  const [invalid, setInvalid] = useState<string | null>(null);
  const catalogue = useBotCatalogue();
  const start = useStartMatch();
  const alertId = useId();
  const opponentGroup = useId();
  const chosen = chosenOpponent(choice, catalogue.catalogue);

  const choose = (action: NewGameAction): void => {
    dispatch(action);
    setInvalid(null);
    // A refusal belongs to the choice that was made; a start in flight is left alone, or
    // its result would be lost.
    if (!start.isPending) {
      start.reset();
    }
  };

  const handleSubmit = (event: SyntheticEvent<HTMLFormElement>): void => {
    event.preventDefault();
    if (chosen === null) {
      setInvalid(NO_OPPONENT_ERROR);
      return;
    }
    const result = toCreateMatchRequest(choice, chosen);
    if (!result.ok) {
      setInvalid(result.error);
      return;
    }
    setInvalid(null);
    start.mutate(result.request, {
      onSuccess: (snapshot) => {
        preferences.setNewGame(toPreferences(choice, chosen));
        onStarted(snapshot.matchId);
      },
      onError: (error) => {
        if (isBotUnavailable(error)) {
          catalogue.refresh();
        }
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
      <BotPicker
        legend="Opponent"
        group={opponentGroup}
        view={catalogue.view}
        selectedId={chosen?.kind === "bot" ? chosen.bot.id : null}
        difficulty={chosen?.kind === "bot" ? chosen.difficulty : null}
        onSelect={(id) => {
          choose({ type: "choose-bot", id });
        }}
        onDifficulty={(difficulty) => {
          choose({ type: "choose-difficulty", difficulty });
        }}
        extra={
          <ChoiceRow
            group={opponentGroup}
            value="hot_seat"
            selected={chosen?.kind === "hot_seat"}
            title="Two players on this device (hot-seat)"
            notes={[HOT_SEAT_NOTE]}
            onSelect={() => {
              choose({ type: "choose-hot-seat" });
            }}
          />
        }
      />
      <ScoringFields
        format={choice.format}
        length={choice.length}
        jacoby={choice.jacoby}
        onFormat={(format) => {
          choose({ type: "choose-format", format });
        }}
        onLength={(text) => {
          choose({ type: "set-length", text });
        }}
        onJacoby={(jacoby) => {
          choose({ type: "set-jacoby", jacoby });
        }}
        invalid={invalid === null ? null : { alertId }}
      />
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
        disabled={start.isPending || chosen === null}
        className="justify-self-start rounded-md bg-ui-accent px-5 py-2 font-semibold text-ui-on-accent disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus"
      >
        {start.isPending ? "Starting…" : "Start the game"}
      </button>
    </form>
  );
}
