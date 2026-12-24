import { useEffect } from "react";
import { useStore } from "zustand";

import type { AnimationQueue, AnimationState } from "./animation-queue";

/**
 * Runs an animation queue while the component is mounted (TY714: the effect subscribes
 * it to its session, and its clean-up stops it), and reads what the board shows.
 *
 * @param queue - The room's animation queue.
 * @returns The shown match and the step playing.
 */
export function useAnimationQueue(queue: AnimationQueue): AnimationState {
  useEffect(() => {
    const controller = new AbortController();
    queue.run(controller.signal);
    return () => {
      controller.abort();
    };
  }, [queue]);
  return useStore(queue.store);
}
