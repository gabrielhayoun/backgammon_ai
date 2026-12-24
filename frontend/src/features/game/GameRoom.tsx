import type { ReactNode } from "react";

import { formatWireIssue } from "../../shared/api";
import {
  type GameSession,
  type SessionNotice,
  useConnectedSession,
  useConnectionStatus,
  useSessionState,
} from "../../shared/game-session";
import type { User } from "../../shared/match";
import { ConnectionBanner } from "./ConnectionBanner";
import { describeEvent, matchTitle, outcomeText } from "./game-room-text";
import { GameTable } from "./GameTable";
import { MovesTab } from "./MovesTab";
import { PlayerCards } from "./PlayerCards";
import { shownPosition, viewerFor } from "./room-view";
import { ScoreBoard } from "./ScoreBoard";
import { OUTLINED_BUTTON, PANEL } from "./styles";
import { useMoveInput } from "./use-move-input";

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

/**
 * The game room (BG-26, BG-27): it keeps the session connected while it is shown, and
 * renders what the session holds: the match's title and score with its Crawford badge,
 * the player cards, the connection's status, the notice, the table (the board with the
 * move input, the action bar and the shortcuts), the last event in words, the match's
 * end and the moves tab. The move input of a pending play lives here, so the board and
 * the pip counts show the moves made before they are confirmed. In hot-seat, the board
 * turns to the side that acts (spec Q004).
 */
export function GameRoom({ session, me, onReload, children }: GameRoomProps) {
  useConnectedSession(session);
  const seats = useSessionState(session, (state) => state.seats);
  const match = useSessionState(session, (state) => state.match);
  const decision = useSessionState(session, (state) => state.decision);
  const answering = useSessionState(session, (state) => state.answering);
  const lastEvent = useSessionState(session, (state) => state.lastEvent);
  const log = useSessionState(session, (state) => state.log);
  const presence = useSessionState(session, (state) => state.presence);
  const notice = useSessionState(session, (state) => state.notice);
  const status = useConnectionStatus(session);

  const game = match?.game ?? null;
  const outcome = match === null ? null : outcomeText(match);
  const pending = outcome === null ? decision : null;
  const play = pending?.kind === "play" ? pending : null;
  const [input, dispatch] = useMoveInput(play);
  const position =
    game === null ? null : shownPosition(game, play?.side ?? null, input);
  const viewer = viewerFor(seats, me.id, pending?.side ?? null, game?.turn ?? null);

  return (
    <div className="grid gap-4">
      <header className={PANEL}>
        {children}
        <h1 className="text-[length:clamp(1.5rem,4vw,2.25rem)] leading-tight font-bold">
          {match === null || seats === null
            ? "Game room"
            : matchTitle(match.settings, seats)}
        </h1>
        {match === null ? null : <ScoreBoard match={match} />}
        {seats === null ? null : (
          <PlayerCards
            seats={seats}
            me={me}
            presence={presence}
            position={position}
            toAct={pending?.side ?? null}
          />
        )}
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
      <GameTable
        game={game}
        position={position}
        match={match}
        decision={pending}
        viewer={viewer}
        busy={answering !== null && answering === pending?.turnId}
        input={input}
        dispatch={dispatch}
        onAct={(command) => {
          session.act(command);
        }}
      />
      <p role="status" aria-label="Last move" className={PANEL}>
        {lastEvent === null
          ? "Moves appear here as they are played."
          : describeEvent(lastEvent.event)}
      </p>
      {outcome === null ? null : <p className={`${PANEL} font-semibold`}>{outcome}</p>}
      <MovesTab log={log} />
    </div>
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
