import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { line } from "../../test/commentary";
import { toUserId } from "../api";
import type { CommentaryLine, Seats } from "../match";
import { ANNOUNCEMENT_GAP_MS } from "./announcement";
import { useThrottledAnnouncement } from "./use-throttled-announcement";

const SEATS: Seats = {
  white: { id: toUserId("u-alice"), displayName: "Alice", kind: "guest" },
  black: { id: toUserId("bot-claude-opus-5-5"), displayName: "Claude", kind: "bot" },
};

function mount(initial: readonly CommentaryLine[]) {
  return renderHook(
    ({ lines }: { lines: readonly CommentaryLine[] }) =>
      useThrottledAnnouncement(lines, SEATS),
    { initialProps: { lines: initial } },
  );
}

function advance(ms: number): void {
  act(() => {
    vi.advanceTimersByTime(ms);
  });
}

describe("useThrottledAnnouncement", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("does not announce what was there when the page opened", () => {
    const { result } = mount([line(2), line(4)]);

    advance(ANNOUNCEMENT_GAP_MS * 3);

    expect(result.current).toBe("");
  });

  it("announces the first new line at once", () => {
    const { result, rerender } = mount([line(2)]);

    rerender({ lines: [line(2), line(4, { text: "Hitting loose." })] });
    advance(0);

    expect(result.current).toBe("Claude, comment: Hitting loose.");
  });

  it("makes the next line wait for the gap, and sums up the lines that wait", () => {
    const { result, rerender } = mount([]);
    rerender({ lines: [line(2, { text: "first" })] });
    advance(0);
    expect(result.current).toBe("Claude, comment: first");

    advance(1_000);
    rerender({ lines: [line(2), line(4, { text: "second" })] });
    advance(1_000);
    rerender({ lines: [line(2), line(4), line(6, { text: "third" })] });
    advance(1_000);
    expect(result.current).toBe("Claude, comment: first");

    advance(1_000);
    expect(result.current).toBe("2 new lines. Latest, Claude, comment: third");
  });

  it("speaks at once again after a quiet gap", () => {
    const { result, rerender } = mount([]);
    rerender({ lines: [line(2, { text: "first" })] });
    advance(0);

    advance(ANNOUNCEMENT_GAP_MS + 1);
    rerender({ lines: [line(2), line(4, { text: "later" })] });
    advance(0);

    expect(result.current).toBe("Claude, comment: later");
  });

  it("announces a line only once", () => {
    const { result, rerender } = mount([]);
    const lines = [line(2, { text: "first" })];
    rerender({ lines });
    advance(0);

    rerender({ lines: [...lines] });
    advance(ANNOUNCEMENT_GAP_MS * 2);

    expect(result.current).toBe("Claude, comment: first");
  });

  it("stops its timer when it unmounts", () => {
    const { result, rerender, unmount } = mount([]);
    rerender({ lines: [line(2)] });

    unmount();
    advance(ANNOUNCEMENT_GAP_MS);

    expect(result.current).toBe("");
  });
});
