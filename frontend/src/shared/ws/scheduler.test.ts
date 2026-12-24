import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { browserScheduler } from "./scheduler";

// The browser scheduler is the only code that touches real timers; Vitest's fake timers
// stand in for them here (TY741's exception for timers).
describe("browserScheduler", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("runs a task once its delay has passed", () => {
    const ran: string[] = [];

    browserScheduler.schedule(500, () => ran.push("task"));
    vi.advanceTimersByTime(499);
    const before = [...ran];
    vi.advanceTimersByTime(1);

    expect(before).toEqual([]);
    expect(ran).toEqual(["task"]);
  });

  it("never runs a cancelled task", () => {
    const ran: string[] = [];

    const cancel = browserScheduler.schedule(500, () => ran.push("task"));
    cancel();
    vi.advanceTimersByTime(1000);

    expect(ran).toEqual([]);
  });
});
