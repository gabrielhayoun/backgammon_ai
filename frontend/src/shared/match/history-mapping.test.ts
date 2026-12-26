import { describe, expect, it } from "vitest";

import {
  COMMENTED_REPLAY,
  FINISHED_REPLAY,
  HISTORY_PAGE,
  type WireSummary,
} from "../../test/replay-fixtures";
import { toMatchId, toUserId } from "../api/wire-ids";
import {
  toHistoryPage,
  toMatchSummary,
  toReplayFrame,
  toReplayPage,
} from "./history-mapping";
import { WireMappingError } from "./match-mapping";

const [HOT_SEAT, WON, LOST] = HISTORY_PAGE.matches as [
  WireSummary,
  WireSummary,
  WireSummary,
];

function failure(run: () => unknown): WireMappingError {
  try {
    run();
  } catch (error) {
    if (error instanceof WireMappingError) {
      return error;
    }
    throw error;
  }
  throw new Error("The mapping did not fail.");
}

describe("toMatchSummary", () => {
  it("maps a match the guest lost to the Random bot", () => {
    expect(toMatchSummary(LOST)).toEqual({
      matchId: toMatchId("m-01a2a7ec"),
      seats: {
        white: { id: toUserId("u-alice"), displayName: "Alice", kind: "guest" },
        black: { id: toUserId("bot-random"), displayName: "Random", kind: "bot" },
      },
      opponent: { id: toUserId("bot-random"), displayName: "Random", kind: "bot" },
      format: { length: 5, jacoby: false },
      score: { white: 0, black: 5 },
      status: "finished",
      winner: "black",
      result: "lost",
      startedAt: "2026-12-24T12:00:00Z",
      finishedAt: "2026-12-24T12:18:20Z",
    });
  });

  it("maps a match in hot-seat that is still played: no opponent, no result", () => {
    const summary = toMatchSummary(HOT_SEAT);

    expect(summary.opponent).toBeNull();
    expect(summary.result).toBeNull();
    expect(summary.winner).toBeNull();
    expect(summary.finishedAt).toBeNull();
    expect(summary.status).toBe("in_progress");
    expect(summary.seats.white).toEqual(summary.seats.black);
  });

  it("maps a money session with its Jacoby rule, and no length", () => {
    const money = toMatchSummary({
      ...WON,
      format: { type: "money", jacoby: true },
    });

    expect(money.format).toEqual({ length: null, jacoby: true });
  });

  it.each([
    {
      case: "a match in progress with a winner",
      change: { ...HOT_SEAT, winner: "white" as const },
      path: "winner",
    },
    {
      case: "a match in progress with an end time",
      change: { ...HOT_SEAT, finished_at: "2026-12-24T15:00:00Z" },
      path: "finished_at",
    },
    {
      case: "a finished match with no winner",
      change: { ...WON, winner: null },
      path: "winner",
    },
    {
      case: "a finished match with no end time",
      change: { ...WON, finished_at: null },
      path: "finished_at",
    },
  ])("refuses $case", ({ change, path }) => {
    expect(failure(() => toMatchSummary(change)).path).toBe(path);
  });
});

describe("toHistoryPage", () => {
  it("maps every line, newest first, and the cursor", () => {
    const page = toHistoryPage(HISTORY_PAGE);

    expect(page.matches.map((match) => match.matchId)).toEqual([
      "m-5d2b9c10",
      "m-3f6a81e4",
      "m-01a2a7ec",
    ]);
    expect(page.nextCursor).toBe(HISTORY_PAGE.next_cursor);
  });

  it("reads the last page, which has no cursor", () => {
    expect(toHistoryPage({ matches: [], next_cursor: null })).toEqual({
      matches: [],
      nextCursor: null,
    });
  });

  it("names the line that is faulty", () => {
    const error = failure(() =>
      toHistoryPage({ ...HISTORY_PAGE, matches: [WON, { ...LOST, winner: null }] }),
    );

    expect(error.path).toBe("matches[1].winner");
  });
});

describe("toReplayFrame and commentary (BG-66, BG-69)", () => {
  it("maps what a bot said with a frame, and no lines for a frame nobody commented on", () => {
    const frames = COMMENTED_REPLAY.frames.map(toReplayFrame);

    expect(
      frames.filter((frame) => frame.commentary.length > 0).map((f) => f.seq),
    ).toEqual([6, 10]);
    expect(frames[5]?.commentary).toEqual([
      {
        seq: 6,
        author: toUserId("bot-claude-opus-5-5"),
        side: "black",
        kind: "comment",
        text: "Splitting my back checkers to meet him.",
      },
    ]);
    expect(frames[0]?.commentary).toEqual([]);
  });

  it("refuses a line that belongs to another frame, at the line", () => {
    const frame = COMMENTED_REPLAY.frames[5];
    const line = frame?.commentary[0];
    if (frame === undefined || line === undefined) {
      throw new Error("the commented match has no comment at frame 6");
    }

    const error = failure(() =>
      toReplayFrame({ ...frame, commentary: [{ ...line, seq: 7 }] }),
    );

    expect(error.path).toBe("commentary[0].seq");
  });
});

describe("toReplayFrame", () => {
  it("maps the event and the match after it", () => {
    const [created, tie, started] = FINISHED_REPLAY.frames.map(toReplayFrame);

    expect(created?.seq).toBe(1);
    expect(created?.event.type).toBe("match_created");
    expect(created?.state.game).toBeNull();
    expect(tie?.event).toEqual({ type: "opening_rolled", dice: [4, 4], opener: null });
    expect(started?.event).toEqual({
      type: "game_started",
      number: 1,
      score: { white: 0, black: 0 },
      crawford: "none",
    });
  });

  it("maps a frame without an analysis to null", () => {
    expect(FINISHED_REPLAY.frames.map(toReplayFrame).map((f) => f.analysis)).toEqual(
      FINISHED_REPLAY.frames.map(() => null),
    );
  });

  it("maps the analysis of a frame: both sides' chances", () => {
    const frame = FINISHED_REPLAY.frames[0];
    if (frame === undefined) {
      throw new Error("the recorded match has no frames");
    }
    const analysed = toReplayFrame({
      ...frame,
      analysis: {
        white: { win: 0.6, gammon: 0.2, backgammon: 0.01, equity: 0.3 },
        black: { win: 0.4, gammon: 0.1, backgammon: 0, equity: -0.3 },
      },
    });
    expect(analysed.analysis).toEqual({
      white: { win: 0.6, gammon: 0.2, backgammon: 0.01, equity: 0.3 },
      black: { win: 0.4, gammon: 0.1, backgammon: 0, equity: -0.3 },
    });
  });
});

describe("toReplayPage", () => {
  it("maps a page that holds the whole match", () => {
    const page = toReplayPage(FINISHED_REPLAY, 0);

    expect(page.matchId).toBe("m-01a2a7ec");
    expect(page.status).toBe("finished");
    expect(page.version).toBe(23);
    expect(page.settings).toEqual({
      length: 5,
      crawford: true,
      jacoby: false,
      maxCube: 64,
      variant: "standard",
    });
    expect(page.frames.map((frame) => frame.seq)).toEqual(
      Array.from({ length: 23 }, (_, index) => index + 1),
    );
    expect(page.nextAfter).toBeNull();
  });

  it("maps a later page, which starts after the seq asked", () => {
    const page = toReplayPage(
      {
        ...FINISHED_REPLAY,
        frames: FINISHED_REPLAY.frames.slice(10, 15),
        next_after: 15,
      },
      10,
    );

    expect(page.frames.map((frame) => frame.seq)).toEqual([11, 12, 13, 14, 15]);
    expect(page.nextAfter).toBe(15);
  });

  it("accepts a page past the end: no frames, no next page", () => {
    const page = toReplayPage({ ...FINISHED_REPLAY, frames: [], next_after: null }, 23);

    expect(page.frames).toEqual([]);
  });

  it.each([
    {
      case: "a first frame that is not the one after `after`",
      page: { ...FINISHED_REPLAY, frames: FINISHED_REPLAY.frames.slice(1, 5) },
      after: 0,
      path: "frames[0].seq",
    },
    {
      case: "a gap between frames",
      page: {
        ...FINISHED_REPLAY,
        frames: [FINISHED_REPLAY.frames[0], FINISHED_REPLAY.frames[2]].flatMap(
          (frame) => (frame === undefined ? [] : [frame]),
        ),
      },
      after: 0,
      path: "frames[1].seq",
    },
    {
      case: "a next page that does not follow the last frame",
      page: {
        ...FINISHED_REPLAY,
        frames: FINISHED_REPLAY.frames.slice(0, 5),
        next_after: 9,
      },
      after: 0,
      path: "next_after",
    },
    {
      case: "a next page without frames",
      page: { ...FINISHED_REPLAY, frames: [], next_after: 4 },
      after: 4,
      path: "next_after",
    },
  ])("refuses $case", ({ page, after, path }) => {
    expect(failure(() => toReplayPage(page, after)).path).toBe(path);
  });
});
