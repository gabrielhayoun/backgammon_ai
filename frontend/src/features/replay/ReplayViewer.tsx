import { type ReactNode, useRef } from "react";

import {
  frameOfIndex,
  indexOfFrame,
  moveThrough,
  pointAt,
  type ReplayCommand,
  winSeries,
} from "../../domain/replay";
import type { MatchId } from "../../shared/api";
import { Board } from "../../shared/board";
import {
  type BotCatalogue,
  type Replay,
  speakersOf,
  type User,
  viewerOf,
} from "../../shared/match";
import { matchTitle, PANEL, PlayerCards, ScoreBoard } from "../../shared/match-ui";
import { chanceNow, chartFramesOf, chartOwner } from "./chart-view";
import { ReplayCommentary } from "./ReplayCommentary";
import { ReplayControls } from "./ReplayControls";
import { ReplayMoveList } from "./ReplayMoveList";
import {
  announcement,
  boardViewOfFrame,
  marksOf,
  positionOfFrame,
} from "./replay-view";
import { useReplayKeys } from "./use-replay-keys";
import { WinChart } from "./WinChart";

/**
 * The links the replay asks the app for (spec Q007): the viewer knows no routes. Each
 * builds a link with the given content.
 */
export interface ReplayLinks {
  /** To the history page. */
  readonly history: (content: ReactNode) => ReactNode;
  /** To the game room of a match. */
  readonly room: (matchId: MatchId, content: ReactNode) => ReactNode;
}

/** Props of {@link ReplayViewer}. */
export interface ReplayViewerProps {
  readonly replay: Replay;
  /** The guest this page plays as: its seat is at the bottom of the board. */
  readonly me: User;
  /**
   * The bot catalogue, which says which bot comments (BG-69); `null` while it loads or
   * when it could not be read.
   */
  readonly bots: BotCatalogue | null;
  /** The `seq` of the event the URL names, if any. */
  readonly frame: number | null;
  /** The viewer moved: the app writes the new `seq` in the URL. */
  readonly onFrameChange: (frame: number) => void;
  readonly links: ReplayLinks;
}

/**
 * The replay viewer (BG-45): the match's title, score (with the Crawford badge) and
 * players; the board, read-only, at the frame shown, with its dice and cube; the current
 * event in words, in a live region, followed by the viewer's chance to win there when the
 * server analysed it; what the bots said with that event (BG-69); the controls and the list of events; and the win-probability chart
 * (BG-70), a view of the same frame that moves the viewer through the same callback. The
 * frame shown is the URL's (`frame`), so the viewer keeps no position of its own (TY710):
 * every control asks the app to move it. Everything drawn is the frame's own state, as the
 * server sent it (ADR-003); nothing animates (spec Q005).
 */
export function ReplayViewer({
  replay,
  me,
  bots,
  frame,
  onFrameChange,
  links,
}: ReplayViewerProps) {
  const keys = useRef<HTMLDivElement>(null);
  const { frames } = replay;
  const marks = frames.map((entry) => marksOf(entry.event));
  const index = indexOfFrame(frame, frames.length);
  const current = frames[index];
  const side = viewerOf(replay.seats, me.id);
  const owner = chartOwner(replay.seats, side);
  const series = winSeries(chartFramesOf(frames, side));
  const chance = pointAt(series, index);

  function go(command: ReplayCommand): void {
    const next = moveThrough(marks, index, command);
    if (next !== index) {
      onFrameChange(frameOfIndex(next));
    }
  }

  useReplayKeys(keys, go);

  if (current === undefined) {
    return <p className={PANEL}>This match has no events to replay.</p>;
  }
  return (
    <div className="grid gap-4">
      <header className={PANEL}>
        <span className="justify-self-start">{links.history("Match history")}</span>
        <h1 className="text-[length:clamp(1.5rem,4vw,2.25rem)] leading-tight font-bold">
          {`Replay: ${matchTitle(replay.settings, replay.seats)}`}
        </h1>
        {replay.status === "in_progress" ? (
          <p>
            This match is still being played, so the replay shows its events so far.{" "}
            {links.room(replay.matchId, "Go to its game room")}
          </p>
        ) : null}
        <ScoreBoard match={current.state} />
        <PlayerCards
          seats={replay.seats}
          me={me}
          presence={null}
          position={positionOfFrame(current)}
          toAct={null}
        />
      </header>
      <Board view={boardViewOfFrame(current)} viewer={side} label="Replay board" />
      <ReplayCommentary
        frame={current}
        seats={replay.seats}
        speakers={speakersOf(replay.seats, bots)}
      />
      <section aria-label="Replay controls" className={PANEL}>
        <p role="status" aria-label="Current event" className="font-semibold">
          {announcement(current, frames.length)}
          {chance === null ? "" : ` ${chanceNow(chance, owner)}`}
        </p>
        <div ref={keys} className="grid gap-3">
          <ReplayControls
            marks={marks}
            index={index}
            onCommand={go}
            onSeek={onFrameChange}
          />
          <ReplayMoveList frames={frames} index={index} onSelect={onFrameChange} />
        </div>
      </section>
      <WinChart
        series={series}
        index={index}
        owner={owner}
        onSeek={onFrameChange}
        onCommand={go}
      />
    </div>
  );
}
