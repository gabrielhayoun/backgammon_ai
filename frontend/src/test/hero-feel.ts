/**
 * The landing hero's feel for tests (BG-76): the game room's animation queue over the hero's
 * session, on a manual clock, with the motion setting and the speed a test chooses.
 */

import { AnimationQueue } from "../shared/animation";
import type { AnimatedSession } from "../app/app-context";
import { ManualScheduler } from "./manual-scheduler";

/** What a test chooses of the hero's feel. */
export interface HeroFeelOptions {
  /** Whether the system asks for reduced motion; no by default. */
  readonly reducedMotion?: boolean;
  /** The animation speed's factor; 1 by default. */
  readonly factor?: number;
}

/**
 * Builds the hero's feel as the app's context does, without the sounds.
 *
 * @param options - The motion setting and the speed.
 * @returns The feel, which has the shape of the hero's (a test helper may not import a
 *   feature), and the manual clock it waits on.
 */
export function createHeroFeel({
  reducedMotion = false,
  factor = 1,
}: HeroFeelOptions = {}) {
  const scheduler = new ManualScheduler();
  const feel = {
    animate: (session: AnimatedSession) =>
      new AnimationQueue({
        session: session.store,
        scheduler,
        timing: () => ({ speed: "normal", reducedMotion }),
        isOwnSide: () => false,
      }),
    scheduler,
    speed: () => factor,
    reducedMotion: () => reducedMotion,
  };
  return { feel, scheduler };
}
