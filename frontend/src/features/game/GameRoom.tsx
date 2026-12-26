import type { ReactNode } from "react";

import { formatWireIssue } from "../../shared/api";
import { type AnimationQueue, useAnimationQueue } from "../../shared/animation";
import { type SoundBoard, useAudioUnlock } from "../../shared/audio";
import {
  type GameSession,
  type SessionNotice,
  useConnectedSession,
  useConnectionStatus,
  useSessionState,
} from "../../shared/game-session";
import { type BotCatalogue, speakersOf, type User } from "../../shared/match";
import {
  BotNotices,
  describeEvent,
  MatchTabs,
  matchTitle,
  OUTLINED_BUTTON,
  outcomeText,
  PANEL,
  PlayerCards,
  ScoreBoard,
} from "../../shared/match-ui";
import { type Preferences, usePreferences } from "../../shared/preferences";
import { ConnectionBanner } from "./ConnectionBanner";
import { FeelSettings } from "./FeelSettings";
import { GameTable } from "./GameTable";

import { shownPosition, viewerFor } from "./room-view";
import { useMoveInput } from "./use-move-input";

/** How the room feels (BG-28): its animation queue, the preferences, the sounds. */
export interface GameFeel {
  /** Plays the session's events on the board; built for this room's session. */
  readonly animations: AnimationQueue;
  readonly preferences: Preferences;
  readonly sounds: SoundBoard;
}

/** Props of {@link GameRoom}. */
export interface GameRoomProps {
  /** The match's session, opened by the room's route. */
  readonly session: GameSession;
  /** The room's animations, preferences and sounds (BG-28). */
  readonly feel: GameFeel;
  /** The guest this page plays as. */
  readonly me: User;
  /**
   * The bot catalogue, which says which bot comments (BG-69); `null` while it loads or
   * when it could not be read: the commentary tab then makes no claim about a bot.
   */
  readonly bots: BotCatalogue | null;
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
 * end, the moves tab and the settings. The move input of a pending play lives here, so
 * the board and the pip counts show the moves made before they are confirmed. In
 * hot-seat, the board turns to the side that acts (BG-27 spec Q004). The board, the
 * score and the cards show the animation queue's state, which follows the session event
 * by event (BG-28); while it plays, the actions wait. Against a bot, the tabs add what it
 * says about its plays, and the connection area says when a seat fell back (BG-69).
 */
export function GameRoom({
  session,
  feel,
  me,
  bots,
  onReload,
  children,
}: GameRoomProps) {
  useConnectedSession(session);
  useAudioUnlock(feel.sounds);
  const shown = useAnimationQueue(feel.animations);
  const seats = useSessionState(session, (state) => state.seats);
  const match = useSessionState(session, (state) => state.match);
  const decision = useSessionState(session, (state) => state.decision);
  const answering = useSessionState(session, (state) => state.answering);
  const lastEvent = useSessionState(session, (state) => state.lastEvent);
  const log = useSessionState(session, (state) => state.log);
  const commentary = useSessionState(session, (state) => state.commentary);
  const announce = usePreferences(
    feel.preferences,
    (state) => state.announceCommentary,
  );
  const presence = useSessionState(session, (state) => state.presence);
  const notice = useSessionState(session, (state) => state.notice);
  const status = useConnectionStatus(session);

  // The queue shows the session's match once every event has played.
  const animating = shown.step !== null || shown.match !== match;
  const shownMatch = shown.match;
  const game = shownMatch?.game ?? null;
  const outcome = shownMatch === null ? null : outcomeText(shownMatch);
  const pending = outcome === null ? decision : null;
  const play = pending?.kind === "play" ? pending : null;
  const [input, dispatch] = useMoveInput(play);
  const position =
    game === null
      ? null
      : animating
        ? game.position
        : shownPosition(game, play?.side ?? null, input);
  const viewer = viewerFor(seats, me.id, pending?.side ?? null, game?.turn ?? null);

  return (
    <div className="grid gap-4">
      <header className={PANEL}>
        {children}
        <h1 className="text-[length:clamp(1.5rem,4vw,2.25rem)] leading-tight font-bold">
          {shownMatch === null || seats === null
            ? "Game room"
            : matchTitle(shownMatch.settings, seats)}
        </h1>
        {shownMatch === null ? null : <ScoreBoard match={shownMatch} />}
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
        <BotNotices lines={commentary} />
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
        match={shownMatch}
        decision={pending}
        viewer={viewer}
        busy={animating || (answering !== null && answering === pending?.turnId)}
        input={input}
        dispatch={dispatch}
        motion={shown.step}
        sounds={feel.sounds}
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
      {seats === null ? null : (
        <MatchTabs
          log={log}
          seats={seats}
          lines={commentary}
          speakers={speakersOf(seats, bots)}
          announce={announce}
        />
      )}
      <FeelSettings preferences={feel.preferences} />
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
