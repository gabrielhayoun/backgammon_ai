import { type SyntheticEvent, useId, useReducer, useState } from "react";

import type { Side } from "../../domain/board";
import { toApiError, type MatchId } from "../../shared/api";
import {
  BotPicker,
  MUTED,
  ratingsNote,
  ScoringFields,
  useBotCatalogue,
} from "../../shared/match-setup";
import { SIDE_NAMES } from "../../shared/match-ui";
import { describeStartFailure, isBotUnavailable } from "./arena-text";
import {
  chosenSeats,
  exhibitionReducer,
  FIRST_CHOICE,
  toStartExhibitionRequest,
} from "./exhibition-choice";
import { useStartExhibition } from "./use-start-exhibition";

/** Props of {@link ExhibitionForm}. */
export interface ExhibitionFormProps {
  /** Called with the new match's id once the server has started it. */
  readonly onStarted: (matchId: MatchId) => void;
}

const SIDES: readonly Side[] = ["white", "black"];

/**
 * The arena's form (BG-71): a bot for White and a bot for Black from the server's
 * catalogue, each with a level where the bot has levels, and how the match is scored.
 * **Start the match** creates the guest session on first use, then the exhibition, and
 * reports its id; the form checks the length itself and shows the server's refusal in an
 * alert. A refusal because a bot is not available any more asks the catalogue again.
 *
 * The form owns what the guest chose (a reducer, TY715); the bots in force are derived
 * from it and from the catalogue at every render, so a bot that is gone never reaches the
 * request. Any two bots may meet, the same one twice included.
 */
export function ExhibitionForm({ onStarted }: ExhibitionFormProps) {
  const [choice, dispatch] = useReducer(exhibitionReducer, FIRST_CHOICE);
  const [invalid, setInvalid] = useState<string | null>(null);
  const catalogue = useBotCatalogue();
  const start = useStartExhibition();
  const alertId = useId();
  const groups = { white: useId(), black: useId() };
  const seats = chosenSeats(choice, catalogue.catalogue);
  const run = catalogue.catalogue?.run ?? null;
  const rated = catalogue.catalogue?.bots.some((bot) => bot.rating !== null) === true;

  const choose = (action: Parameters<typeof dispatch>[0]): void => {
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
    const result = toStartExhibitionRequest(choice, seats);
    if (!result.ok) {
      setInvalid(result.error);
      return;
    }
    setInvalid(null);
    start.mutate(result.request, {
      onSuccess: (exhibition) => {
        onStarted(exhibition.matchId);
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
    (start.error === null ? null : describeStartFailure(toApiError(start.error)));

  return (
    <form
      aria-label="New bot match"
      noValidate
      className="grid gap-4"
      onSubmit={handleSubmit}
    >
      <div className="grid gap-4 md:grid-cols-2">
        {SIDES.map((side) => (
          <BotPicker
            key={side}
            legend={SIDE_NAMES[side]}
            group={groups[side]}
            view={catalogue.view}
            selectedId={seats[side]?.bot.id ?? null}
            difficulty={seats[side]?.difficulty ?? null}
            showRatingsNote={false}
            onSelect={(id) => {
              choose({ type: "choose-bot", side, id });
            }}
            onDifficulty={(difficulty) => {
              choose({ type: "choose-difficulty", side, difficulty });
            }}
          />
        ))}
      </div>
      {rated && run !== null ? <p className={MUTED}>{ratingsNote(run)}</p> : null}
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
        disabled={start.isPending || seats.white === null || seats.black === null}
        className="justify-self-start rounded-md bg-ui-accent px-5 py-2 font-semibold text-ui-on-accent disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus"
      >
        {start.isPending ? "Starting…" : "Start the match"}
      </button>
    </form>
  );
}
