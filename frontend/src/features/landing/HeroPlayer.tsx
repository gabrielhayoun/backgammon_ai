import { useEffect, useReducer, useState } from "react";

import { type AnimationQueue, useAnimationQueue } from "../../shared/animation";
import { Board, OPENING_VIEW } from "../../shared/board";
import { boardViewOf, type Replay } from "../../shared/match";
import type { Scheduler } from "../../shared/ws";
import { dwellMs, heroReducer, initialHeroState } from "./hero-player";
import { HeroControls } from "./HeroControls";
import { HeroFrame } from "./HeroFrame";
import { HeroSession } from "./hero-session";
import { describeHero } from "./landing-text";

/** What the hero asks the app for: the game room's animation queue, and the time. */
export interface HeroFeel {
  /** Builds the animation queue that plays a session's events on the board, silently. */
  readonly animate: (session: HeroSession) => AnimationQueue;
  /** Waits between the frames, as the queue waits between its steps. */
  readonly scheduler: Scheduler;
  /** The guest's animation speed as a factor of the base durations, read at each frame. */
  readonly speed: () => number;
  /** Whether the system asks for reduced motion now, read when the hero starts. */
  readonly reducedMotion: () => boolean;
}

/** Props of {@link HeroPlayer}. */
export interface HeroPlayerProps {
  readonly replay: Replay;
  readonly feel: HeroFeel;
}

/**
 * The hero's player (BG-76): the recorded match on the game room's own board and
 * animation queue, one frame after another, looping. A reducer holds what it does and
 * which frame it shows (TY715); the effects only keep the session at that frame and arm
 * the clock for the next (TY714). The state shown is the recording's, as the server
 * wrote it (ADR-003). With reduced motion the replay starts paused on a still position
 * and waits for the visitor to press Play; the control pauses it at any time (WCAG
 * 2.2.2). It takes no focus and announces nothing.
 */
export function HeroPlayer({ replay, feel }: HeroPlayerProps) {
  const [state, dispatch] = useReducer(heroReducer, replay, (recording) =>
    initialHeroState(recording.frames, feel.reducedMotion()),
  );
  const [session] = useState(() => new HeroSession(replay, state.index));
  const [queue] = useState(() => feel.animate(session));
  const shown = useAnimationQueue(queue);

  const { index, last, playing } = state;
  useEffect(() => {
    session.show(index);
  }, [session, index]);

  const frame = replay.frames[index];
  const { scheduler, speed, reducedMotion } = feel;
  useEffect(() => {
    if (!playing || frame === undefined) {
      return undefined;
    }
    const wait = dwellMs(frame, {
      factor: speed(),
      reducedMotion: reducedMotion(),
      isLast: index === last,
    });
    return scheduler.schedule(wait, () => {
      dispatch({ type: "tick" });
    });
  }, [playing, frame, index, last, scheduler, speed, reducedMotion]);

  const game = shown.match?.game ?? null;
  return (
    <HeroFrame
      caption={describeHero(replay, false)}
      board={
        <Board
          view={game === null ? OPENING_VIEW : boardViewOf(game)}
          viewer="white"
          motion={shown.step}
          label="Recorded game"
        />
      }
      controls={
        <HeroControls
          playing={playing}
          disabled={false}
          onToggle={() => {
            dispatch({ type: playing ? "pause" : "play" });
          }}
        />
      }
    />
  );
}
