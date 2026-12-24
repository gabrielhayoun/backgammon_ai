/**
 * A scheduler whose time moves only when a test says so (N005): `WsClient` waits through
 * it, so reconnection delays are checked without real timers.
 */

import type { Scheduler } from "../shared/ws/scheduler";

interface Task {
  readonly at: number;
  readonly run: () => void;
  cancelled: boolean;
}

export class ManualScheduler implements Scheduler {
  #now = 0;
  readonly #tasks: Task[] = [];

  readonly schedule = (delayMs: number, run: () => void): (() => void) => {
    const task: Task = { at: this.#now + delayMs, run, cancelled: false };
    this.#tasks.push(task);
    return () => {
      task.cancelled = true;
    };
  };

  /** The delays, from now, of the tasks still waiting, soonest first. */
  get pending(): readonly number[] {
    return this.#waiting().map((task) => task.at - this.#now);
  }

  /**
   * Moves time forward, running every task that falls due, in time order, including
   * tasks scheduled meanwhile.
   *
   * @param ms - How far to move.
   */
  advance(ms: number): void {
    const end = this.#now + ms;
    for (let task = this.#next(end); task !== undefined; task = this.#next(end)) {
      this.#now = task.at;
      task.cancelled = true;
      task.run();
    }
    this.#now = end;
  }

  /** Runs the next waiting task, whatever its delay. */
  runNext(): void {
    const [task] = this.#waiting();
    if (task === undefined) {
      throw new Error("No task is waiting.");
    }
    this.advance(task.at - this.#now);
  }

  #waiting(): readonly Task[] {
    return this.#tasks.filter((task) => !task.cancelled).sort((a, b) => a.at - b.at);
  }

  #next(end: number): Task | undefined {
    const [task] = this.#waiting();
    return task !== undefined && task.at <= end ? task : undefined;
  }
}
