import { useRef, useState } from "react";

import type { BoardPosition, BoardTarget, Side } from "../../domain/board";
import {
  inputView,
  moveInput,
  type MoveInputAction,
  type MoveInputState,
  pipOfTarget,
  resolveNotation,
  targetOfPip,
} from "../../domain/move";
import type { PlayId, TurnId } from "../../shared/api";
import type { SoundPlayer } from "../../shared/audio";
import { Board, type BoardInput, type BoardMotion } from "../../shared/board";
import {
  boardViewOf,
  type Decision,
  type GameCommand,
  type GameState,
  type MatchState,
} from "../../shared/match";
import { ActionBar, type PlayControls } from "./ActionBar";
import { MoveChoice } from "./MoveChoice";
import { describeInput, notationErrorText } from "./move-input-text";
import type { Shortcut } from "./shortcuts";
import { ShortcutList } from "./ShortcutList";
import { PANEL } from "../../shared/match-ui";
import { useShortcuts } from "./use-shortcuts";

/** Props of {@link GameTable}. */
export interface GameTableProps {
  /** The game as the server sent it; `null` between games. */
  readonly game: GameState | null;
  /** The position to draw: the game's, with the pending play's moves. */
  readonly position: BoardPosition | null;
  readonly match: MatchState | null;
  /** The decision this page owes, if any. */
  readonly decision: Decision | null;
  /** The side drawn at the bottom. */
  readonly viewer: Side;
  /** While a command answers the decision. */
  readonly busy: boolean;
  /** The move input of a pending play decision. */
  readonly input: MoveInputState<PlayId> | null;
  readonly dispatch: (action: MoveInputAction) => void;
  /** What the board animates now (BG-28). */
  readonly motion?: BoardMotion | null;
  /** Plays the sounds of the player's own moves (BG-28). */
  readonly sounds?: SoundPlayer;
  readonly onAct: (command: GameCommand) => void;
}

/**
 * The table (BG-27): the board, which takes the move input while a play is pending, the
 * choice between routes, the live region that says what each input did, the action bar,
 * and the keyboard shortcuts. Every move only follows the server's graph (ADR-003); the
 * play is sent when it is confirmed.
 */
export function GameTable({
  game,
  position,
  match,
  decision,
  viewer,
  busy,
  input,
  dispatch,
  motion = null,
  sounds,
  onAct,
}: GameTableProps) {
  const notationRef = useRef<HTMLInputElement>(null);
  const resignToggleRef = useRef<HTMLButtonElement>(null);
  const [resignTurn, setResignTurn] = useState<TurnId | null>(null);
  const resignOpen = resignTurn !== null && resignTurn === decision?.turnId;
  const mover = decision?.kind === "play" ? decision.side : null;
  const view = input === null ? null : inputView(input);
  const toTarget = (pip: number): BoardTarget =>
    targetOfPip(pip, mover ?? viewer, viewer);
  const toPip = (target: BoardTarget | null): number | null =>
    target === null ? null : pipOfTarget(target, mover ?? viewer, viewer);
  const playId = input?.walk.playId ?? null;
  const canUndo = !busy && (input?.stops.length ?? 0) > 0;
  const canConfirm = !busy && playId !== null;

  /** Dispatches an input action, with the sound of the moves it makes (BG-28). */
  function step(action: MoveInputAction): void {
    if (input !== null && sounds !== undefined) {
      const next = moveInput(input, action);
      if (next.outcome?.kind === "moved" && next.outcome !== input.outcome) {
        const moves = [...next.outcome.moves, ...next.outcome.forced];
        sounds.play(moves.some((move) => move.hit) ? "hit" : "checker");
      }
    }
    dispatch(action);
  }

  function send(command: GameCommand): boolean {
    if (decision === null || busy || !decision.actions.includes(command.type)) {
      return false;
    }
    onAct(command);
    return true;
  }

  function confirm(): boolean {
    return canConfirm && send({ type: "submit_play", playId });
  }

  function setResignOpen(open: boolean): void {
    setResignTurn(open && decision !== null ? decision.turnId : null);
  }

  function onShortcut(shortcut: Shortcut): boolean {
    switch (shortcut) {
      case "roll":
        return send({ type: "roll" });
      case "double":
        return send({ type: "offer_double" });
      case "undo":
        if (canUndo) {
          step({ type: "undo" });
        }
        return canUndo;
      case "confirm":
        return confirm();
      case "resign": {
        const can = !busy && decision?.actions.includes("offer_resign") === true;
        if (can) {
          setResignOpen(true);
        }
        return can;
      }
      case "notation":
        notationRef.current?.focus();
        return notationRef.current !== null;
      case "cancel":
        if (resignOpen) {
          setResignOpen(false);
          resignToggleRef.current?.focus();
          return true;
        }
        if (input !== null && input.kind !== "idle") {
          step({ type: "cancel" });
          return true;
        }
        return false;
    }
  }

  useShortcuts(onShortcut);

  const boardInput: BoardInput | undefined =
    view === null || mover === null || busy
      ? undefined
      : {
          side: mover,
          movable: view.sources.map(toTarget),
          selected: view.selected === null ? null : toTarget(view.selected),
          onPress: (target) => {
            step({ type: "press", pip: toPip(target) });
          },
          onDragStart: (target) => {
            step({ type: "drag-start", pip: toPip(target) });
          },
          onDragEnd: (target) => {
            step({ type: "drag-end", pip: toPip(target) });
          },
        };

  const play: PlayControls | null =
    input === null
      ? null
      : {
          diceLeft: input.walk.node.diceLeft,
          canUndo,
          canConfirm,
          onUndo: () => {
            step({ type: "undo" });
          },
          onConfirm: () => {
            confirm();
          },
          onType: (text) => {
            const result = resolveNotation(input.walk, text);
            if (!result.ok) {
              return notationErrorText(result.error);
            }
            step({ type: "walk", edges: result.edges });
            return null;
          },
          notationRef,
        };

  return (
    <>
      {game === null || position === null ? (
        <p className={PANEL}>The game starts in a moment.</p>
      ) : (
        <Board
          view={{ ...boardViewOf(game), position }}
          viewer={viewer}
          highlights={view?.destinations.map(toTarget) ?? []}
          motion={motion}
          {...(boardInput === undefined ? {} : { input: boardInput })}
        />
      )}
      {input?.kind === "choosing" ? (
        <MoveChoice
          source={input.source}
          destination={input.destination}
          onChoose={(index) => {
            step({ type: "choose", index });
          }}
          onCancel={() => {
            step({ type: "cancel" });
          }}
        />
      ) : null}
      <p
        role="status"
        aria-label="Move input"
        className={input === null ? "sr-only" : `${PANEL} min-h-6`}
      >
        {input === null ? "" : describeInput(input)}
      </p>
      {decision === null ? null : (
        <ActionBar
          decision={decision}
          match={match}
          busy={busy}
          play={play}
          resignOpen={resignOpen}
          onResignOpenChange={setResignOpen}
          resignToggleRef={resignToggleRef}
          onAct={onAct}
        />
      )}
      <ShortcutList />
    </>
  );
}
