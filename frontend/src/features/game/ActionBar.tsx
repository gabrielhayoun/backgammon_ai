import { type Ref, useEffect, useId, useRef } from "react";

import type { DieValue } from "../../domain/board";
import type { Decision, GameCommand, MatchState } from "../../shared/match";
import { type ActionButton, actionsOf, decisionPrompt } from "./game-room-text";
import { diceLeftText } from "./move-input-text";
import { NotationForm } from "./NotationForm";
import { SHORTCUT_KEYS } from "./shortcuts";
import { BUTTON, OUTLINED_BUTTON, PANEL } from "../../shared/match-ui";

/** What a play decision adds to the action bar: the dice left, undo, confirm, typing. */
export interface PlayControls {
  readonly diceLeft: readonly DieValue[];
  readonly canUndo: boolean;
  readonly canConfirm: boolean;
  readonly onUndo: () => void;
  readonly onConfirm: () => void;
  /** Plays typed moves; returns why they were refused, or `null`. */
  readonly onType: (text: string) => string | null;
  readonly notationRef: Ref<HTMLInputElement>;
}

/** Props of {@link ActionBar}. */
export interface ActionBarProps {
  /** The decision this page owes. */
  readonly decision: Decision;
  /** The match, for the level of a resignation. */
  readonly match: MatchState | null;
  /** While a command answers the decision, or the board is still catching up. */
  readonly busy: boolean;
  /** The play's controls, for a play decision only. */
  readonly play: PlayControls | null;
  /** Whether the resign levels are shown. */
  readonly resignOpen: boolean;
  readonly onResignOpenChange: (open: boolean) => void;
  readonly resignToggleRef?: Ref<HTMLButtonElement>;
  /** Sends a command for the decision. */
  readonly onAct: (command: GameCommand) => void;
}

/** The commands that have a shortcut of their own, with its key. */
const COMMAND_KEYS: ReadonlyMap<string, string> = new Map([
  ["roll", SHORTCUT_KEYS.roll],
  ["offer_double", SHORTCUT_KEYS.double],
]);

function shortcutOf(button: ActionButton): string | undefined {
  return COMMAND_KEYS.get(button.command.type);
}

/**
 * The action bar (BG-27): what the pending decision asks, and only the actions it lists
 * (N001): a button per command, the resign levels behind one button, and for a play the
 * dice left, Undo, Confirm and typed moves. Nothing here decides what is allowed: the
 * server's `actions` and the walk of its graph do.
 */
export function ActionBar({
  decision,
  match,
  busy,
  play,
  resignOpen,
  onResignOpenChange,
  resignToggleRef,
  onAct,
}: ActionBarProps) {
  const headingId = useId();
  const levelsId = useId();
  const buttons = actionsOf(decision.actions);
  const commands = buttons.filter((button) => button.command.type !== "offer_resign");
  const levels = buttons.filter((button) => button.command.type === "offer_resign");
  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="text-xl font-bold">
        Your decision
      </h2>
      <p>{decisionPrompt(decision, match)}</p>
      {play === null ? null : (
        <p className="font-semibold">{diceLeftText(play.diceLeft)}</p>
      )}
      <div className="flex flex-wrap gap-2">
        {play === null ? null : (
          <>
            <button
              type="button"
              className={OUTLINED_BUTTON}
              disabled={busy || !play.canUndo}
              aria-keyshortcuts={SHORTCUT_KEYS.undo}
              onClick={play.onUndo}
            >
              Undo
            </button>
            <button
              type="button"
              className={BUTTON}
              disabled={busy || !play.canConfirm}
              aria-keyshortcuts={SHORTCUT_KEYS.confirm}
              onClick={play.onConfirm}
            >
              Confirm the play
            </button>
          </>
        )}
        {commands.map((button) => (
          <button
            key={button.label}
            type="button"
            className={BUTTON}
            disabled={busy}
            aria-keyshortcuts={shortcutOf(button)}
            onClick={() => {
              onAct(button.command);
            }}
          >
            {button.label}
          </button>
        ))}
        {levels.length === 0 ? null : (
          // Resigning is never the main action: its button is outlined.
          <button
            ref={resignToggleRef}
            type="button"
            className={OUTLINED_BUTTON}
            disabled={busy}
            aria-expanded={resignOpen}
            aria-controls={levelsId}
            aria-keyshortcuts={SHORTCUT_KEYS.resign}
            onClick={() => {
              onResignOpenChange(!resignOpen);
            }}
          >
            Resign
          </button>
        )}
      </div>
      {resignOpen && levels.length > 0 ? (
        <ResignLevels
          id={levelsId}
          levels={levels}
          busy={busy}
          onChoose={(command) => {
            onResignOpenChange(false);
            onAct(command);
          }}
        />
      ) : null}
      {play === null ? null : (
        <NotationForm
          onPlay={play.onType}
          disabled={busy}
          inputRef={play.notationRef}
        />
      )}
    </section>
  );
}

interface ResignLevelsProps {
  readonly id: string;
  readonly levels: readonly ActionButton[];
  readonly busy: boolean;
  readonly onChoose: (command: GameCommand) => void;
}

/** The three resign levels; the first takes the focus when they open. */
function ResignLevels({ id, levels, busy, onChoose }: ResignLevelsProps) {
  const first = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    first.current?.focus();
  }, []);
  return (
    <div
      id={id}
      role="group"
      aria-label="Resign levels"
      className="flex flex-wrap gap-2"
    >
      {levels.map((level, index) => (
        <button
          key={level.label}
          ref={index === 0 ? first : undefined}
          type="button"
          className={OUTLINED_BUTTON}
          disabled={busy}
          onClick={() => {
            onChoose(level.command);
          }}
        >
          {level.label}
        </button>
      ))}
    </div>
  );
}
