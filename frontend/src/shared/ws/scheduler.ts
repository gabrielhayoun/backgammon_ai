/**
 * Runs tasks later. `WsClient` waits between reconnections through a scheduler, so tests
 * pass a manual one and never wait for real time.
 */
export interface Scheduler {
  /**
   * Runs a task once, after a delay.
   *
   * @param delayMs - How long to wait, in milliseconds.
   * @param task - What to run.
   * @returns A function that cancels the task if it has not run yet.
   */
  readonly schedule: (delayMs: number, task: () => void) => () => void;
}

/** The scheduler of the browser's timers. */
export const browserScheduler: Scheduler = Object.freeze({
  schedule: (delayMs: number, task: () => void) => {
    const timer = setTimeout(task, delayMs);
    return () => {
      clearTimeout(timer);
    };
  },
});
