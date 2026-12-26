import type { ReactNode } from "react";

import { type AnimationQueue, useAnimationQueue } from "../../shared/animation";
import { type SoundBoard, useAudioUnlock } from "../../shared/audio";
import { Board } from "../../shared/board";
import {
  type WatchSession,
  useConnectedSession,
  useConnectionStatus,
  useWatchState,
} from "../../shared/game-session";
import type { MatchId } from "../../shared/api";
import { type BotCatalogue, boardViewOf, speakersOf } from "../../shared/match";
import {
  BADGE,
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
import {
  FeelControls,
  type Preferences,
  usePreferences,
} from "../../shared/preferences";
import { WatchConnection } from "./WatchConnection";

/** How the watch view feels: its animation queue, the preferences, the sounds. */
export interface WatchFeel {
  /** Plays the session's events on the board; built for this session. */
  readonly animations: AnimationQueue;
  readonly preferences: Preferences;
  readonly sounds: SoundBoard;
}

/** The links the watch view asks the app for: it knows no routes. */
export interface WatchLinks {
  /** To the arena page. */
  readonly arena: (content: ReactNode) => ReactNode;
  /** To the replay of this match, which the viewer offers once the match is over. */
  readonly replay: (matchId: MatchId, content: ReactNode) => ReactNode;
}

/** Props of {@link WatchRoom}. */
export interface WatchRoomProps {
  /** The match's watcher session, opened by the route. */
  readonly session: WatchSession;
  /** The view's animations, preferences and sounds. */
  readonly feel: WatchFeel;
  /**
   * The bot catalogue, which says which bot comments (BG-69); `null` while it loads or
   * when it could not be read.
   */
  readonly bots: BotCatalogue | null;
  /** Reloads the page, for a client the server no longer speaks to. */
  readonly onReload: () => void;
  readonly links: WatchLinks;
}

/**
 * The watch view (BG-71, US-19): a game room with nothing to do. It keeps the watcher
 * session connected while it is shown and renders what the session holds: the match's
 * title, a banner that says that the visitor is watching, the score with its Crawford
 * badge, the player cards, the connection's status, the board from the fixed perspective
 * the server sent, the last event in words in a live region, the match's end with a link
 * to its replay, and the tabs (the moves, and what the bots say about their plays: BG-69). It has no action bar, no move input and no shortcut
 * that acts: the session it reads has no way to send a command. The board and the cards
 * show the animation queue's state, which follows the session event by event, with the
 * speed and the reduced-motion setting of the preferences.
 */
export function WatchRoom({ session, feel, bots, onReload, links }: WatchRoomProps) {
  useConnectedSession(session);
  useAudioUnlock(feel.sounds);
  const shown = useAnimationQueue(feel.animations);
  const seats = useWatchState(session, (state) => state.seats);
  const perspective = useWatchState(session, (state) => state.perspective);
  const lastEvent = useWatchState(session, (state) => state.lastEvent);
  const log = useWatchState(session, (state) => state.log);
  const commentary = useWatchState(session, (state) => state.commentary);
  const announce = usePreferences(
    feel.preferences,
    (state) => state.announceCommentary,
  );
  const presence = useWatchState(session, (state) => state.presence);
  const notice = useWatchState(session, (state) => state.notice);
  const status = useConnectionStatus(session);

  const match = shown.match;
  const game = match?.game ?? null;
  const outcome = match === null ? null : outcomeText(match);
  return (
    <div className="grid gap-4">
      <header className={PANEL}>
        <span className="justify-self-start">{links.arena("The arena")}</span>
        <h1 className="text-[length:clamp(1.5rem,4vw,2.25rem)] leading-tight font-bold">
          {match === null || seats === null
            ? "Bot match"
            : matchTitle(match.settings, seats)}
        </h1>
        <p className="flex flex-wrap items-center gap-2">
          <span className={BADGE}>Watching</span>
          <span>
            You are watching this match: the bots decide, and you cannot move.
          </span>
        </p>
        {match === null ? null : <ScoreBoard match={match} />}
        {seats === null ? null : (
          <PlayerCards
            seats={seats}
            me={null}
            presence={presence}
            position={game?.position ?? null}
            toAct={null}
          />
        )}
        <WatchConnection status={status} onReload={onReload} />
        <BotNotices lines={commentary} />
      </header>
      {notice === null ? null : (
        <div role="alert" className={PANEL}>
          <p className="font-semibold">{notice.text}</p>
          <button
            type="button"
            className={`justify-self-start ${OUTLINED_BUTTON}`}
            onClick={() => {
              session.dismissNotice();
            }}
          >
            Dismiss
          </button>
        </div>
      )}
      {game === null ? (
        <p className={PANEL}>The game starts in a moment.</p>
      ) : (
        <Board view={boardViewOf(game)} viewer={perspective} motion={shown.step} />
      )}
      <p role="status" aria-label="Last move" className={PANEL}>
        {lastEvent === null
          ? "Moves appear here as they are played."
          : describeEvent(lastEvent.event)}
      </p>
      {outcome === null ? null : (
        <p className={`${PANEL} font-semibold`}>
          {outcome} {links.replay(session.matchId, "Replay this match")}
        </p>
      )}
      {seats === null ? null : (
        <MatchTabs
          log={log}
          seats={seats}
          lines={commentary}
          speakers={speakersOf(seats, bots)}
          announce={announce}
        />
      )}
      <details className="mx-4 rounded-xl border border-ui-border bg-ui-surface px-4 py-2 sm:mx-0">
        <summary className="cursor-pointer rounded-md font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus">
          Settings
        </summary>
        <div className="mt-2">
          <FeelControls preferences={feel.preferences} />
        </div>
      </details>
    </div>
  );
}
