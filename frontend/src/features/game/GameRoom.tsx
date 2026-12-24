import type { ReactNode } from "react";

import type { Side } from "../../domain/board";
import { formatWireIssue } from "../../shared/api";
import { Board } from "../../shared/board";
import {
  type GameSession,
  type SessionNotice,
  useConnectedSession,
  useConnectionStatus,
  useSessionState,
} from "../../shared/game-session";
import {
  boardViewOf,
  type Presence,
  type Seats,
  type User,
  viewerOf,
} from "../../shared/match";
import { ConnectionBanner } from "./ConnectionBanner";
import { DecisionPanel } from "./DecisionPanel";
import {
  describeEvent,
  matchTitle,
  outcomeText,
  scoreText,
  SIDE_NAMES,
} from "./game-room-text";
import { OUTLINED_BUTTON, PANEL } from "./styles";

/** Props of {@link GameRoom}. */
export interface GameRoomProps {
  /** The match's session, opened by the room's route. */
  readonly session: GameSession;
  /** The guest this page plays as. */
  readonly me: User;
  /** Reloads the page, for a client the server no longer speaks to. */
  readonly onReload: () => void;
  /** Shown at the top of the room's header, such as the app's link to a new game. */
  readonly children?: ReactNode;
}

const SIDES: readonly Side[] = ["white", "black"];

/**
 * The game room's shell (BG-26): it keeps the session connected while it is shown, and
 * renders what the session holds: the match's title and score, the players and their
 * presence, the connection's status, the board of the current game (read-only, the
 * player's side at the bottom), the last event in words, the pending decision with its
 * actions, the notice, and the match's end. BG-27 adds the move input, the player cards
 * and the action bar on the same session.
 */
export function GameRoom({ session, me, onReload, children }: GameRoomProps) {
  useConnectedSession(session);
  const seats = useSessionState(session, (state) => state.seats);
  const match = useSessionState(session, (state) => state.match);
  const decision = useSessionState(session, (state) => state.decision);
  const answering = useSessionState(session, (state) => state.answering);
  const lastEvent = useSessionState(session, (state) => state.lastEvent);
  const presence = useSessionState(session, (state) => state.presence);
  const notice = useSessionState(session, (state) => state.notice);
  const status = useConnectionStatus(session);

  const game = match?.game ?? null;
  const outcome = match === null ? null : outcomeText(match);
  const viewer: Side = seats === null ? "white" : viewerOf(seats, me.id);

  return (
    <div className="grid gap-4">
      <header className={PANEL}>
        {children}
        <h1 className="text-[length:clamp(1.5rem,4vw,2.25rem)] leading-tight font-bold">
          {match === null || seats === null
            ? "Game room"
            : matchTitle(match.settings, seats)}
        </h1>
        {match === null ? null : <p>{scoreText(match)}</p>}
        {seats === null ? null : <Players seats={seats} me={me} presence={presence} />}
        <ConnectionBanner status={status} onReload={onReload} />
      </header>
      {notice === null ? null : (
        <Notice
          notice={notice}
          onDismiss={() => {
            session.dismissNotice();
          }}
        />
      )}
      {game === null ? (
        <p className={PANEL}>The game starts in a moment.</p>
      ) : (
        <Board view={boardViewOf(game)} viewer={viewer} />
      )}
      <p role="status" aria-label="Last move" className={PANEL}>
        {lastEvent === null
          ? "Moves appear here as they are played."
          : describeEvent(lastEvent.event)}
      </p>
      {outcome === null ? null : <p className={`${PANEL} font-semibold`}>{outcome}</p>}
      {decision === null || outcome !== null ? null : (
        <DecisionPanel
          decision={decision}
          match={match}
          busy={answering === decision.turnId}
          onAct={(command) => {
            session.act(command);
          }}
        />
      )}
    </div>
  );
}

interface PlayersProps {
  readonly seats: Seats;
  readonly me: User;
  readonly presence: Presence | null;
}

function Players({ seats, me, presence }: PlayersProps) {
  return (
    <ul aria-label="Players" className="grid gap-0.5 text-ui-text-muted">
      {SIDES.map((side) => {
        const player = seats[side];
        const you = player.id === me.id ? " (you)" : "";
        const online = presence === null ? "" : `, ${presence[side]}`;
        return (
          <li
            key={side}
          >{`${SIDE_NAMES[side]}: ${player.displayName}${you}${online}`}</li>
        );
      })}
    </ul>
  );
}

interface NoticeProps {
  readonly notice: SessionNotice;
  readonly onDismiss: () => void;
}

function Notice({ notice, onDismiss }: NoticeProps) {
  return (
    <div role="alert" className={PANEL}>
      <p className="font-semibold">{notice.text}</p>
      {notice.kind === "invalid-frame" ? (
        <details>
          <summary>Details for developers</summary>
          <pre className="text-sm whitespace-pre-wrap">
            {notice.issues.map(formatWireIssue).join("\n")}
          </pre>
        </details>
      ) : null}
      <button
        type="button"
        className={`justify-self-start ${OUTLINED_BUTTON}`}
        onClick={onDismiss}
      >
        Dismiss
      </button>
    </div>
  );
}
