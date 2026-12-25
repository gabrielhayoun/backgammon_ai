import type { UserId } from "../shared/api";
import { AnimationQueue } from "../shared/animation";
import { SoundBoard } from "../shared/audio";
import type { AnimatedSession } from "../app/app-context";
import {
  Preferences,
  type KeyValueStorage,
  prefersReducedMotion,
} from "../shared/preferences";
import type { Scheduler } from "../shared/ws";
import { asAudioContext, FakeAudioContext } from "./fake-audio";

/** The room's animation queue, preferences and sounds, as the app builds them. */
export interface TestFeel {
  readonly animations: AnimationQueue;
  readonly preferences: Preferences;
  readonly sounds: SoundBoard;
  /** The fake audio context the sounds play on. */
  readonly audio: FakeAudioContext;
}

/**
 * Builds a room's feel as the app's loader does (BG-28), over a test session's clock:
 * the queue reads the speed from the preferences and reduced motion from the
 * `matchMedia` shim (`setPrefersReducedMotion`), and the sounds play on a fake context.
 *
 * @param session - The room's session.
 * @param scheduler - Its clock, which the animations wait on too.
 * @param me - The user the page plays as: their sides' plays are not animated; `null`
 *   for a watcher, whose every play is.
 * @param storage - Where the preferences are kept; nowhere when left out.
 * @returns The feel, and the fake audio context.
 */
export function createTestFeel(
  session: AnimatedSession,
  scheduler: Scheduler,
  me: UserId | null,
  storage: KeyValueStorage | null = null,
): TestFeel {
  const preferences = new Preferences(storage);
  const audio = new FakeAudioContext();
  const sounds = new SoundBoard({
    createContext: () => asAudioContext(audio),
    enabled: () => preferences.store.getState().sound,
  });
  const animations = new AnimationQueue({
    session: session.store,
    scheduler,
    timing: () => ({
      speed: preferences.store.getState().speed,
      reducedMotion: prefersReducedMotion(),
    }),
    sounds,
    isOwnSide: (side) =>
      me !== null && session.store.getState().seats?.[side].id === me,
  });
  return { animations, preferences, sounds, audio };
}
