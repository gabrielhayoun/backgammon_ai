import { describe, expect, it } from "vitest";

import { type MatchSummary, toMatchSummary } from "../../shared/match";
import { HISTORY_PAGE } from "../../test/replay-fixtures";
import {
  formatStarted,
  matchLabel,
  outcomeLine,
  replayLinkLabel,
  roomLinkLabel,
} from "./history-text";

const [HOT_SEAT_ROW, WON_ROW, LOST_ROW] = HISTORY_PAGE.matches.map(toMatchSummary) as [
  MatchSummary,
  MatchSummary,
  MatchSummary,
];

// Alice plays Black against Random: her score is Black's.
const AS_BLACK: MatchSummary = {
  ...LOST_ROW,
  seats: { white: LOST_ROW.seats.black, black: LOST_ROW.seats.white },
  score: { white: 5, black: 0 },
  winner: "white",
};
const MONEY: MatchSummary = { ...WON_ROW, format: { length: null, jacoby: true } };

describe("matchLabel", () => {
  it.each([
    { summary: LOST_ROW, label: "5-point match against Random" },
    { summary: HOT_SEAT_ROW, label: "3-point match in hot-seat" },
    { summary: MONEY, label: "Money game with the Jacoby rule against Random" },
  ])("names $label", ({ summary, label }) => {
    expect(matchLabel(summary)).toBe(label);
  });
});

describe("outcomeLine", () => {
  it.each([
    { name: "a match won", summary: WON_ROW, line: "Won 3 to 1" },
    { name: "a match lost", summary: LOST_ROW, line: "Lost 0 to 5" },
    { name: "a match lost as Black", summary: AS_BLACK, line: "Lost 0 to 5" },
    {
      name: "a match in progress",
      summary: {
        ...WON_ROW,
        status: "in_progress",
        winner: null,
        result: null,
        finishedAt: null,
      } satisfies MatchSummary,
      line: "In progress, 3 to 1",
    },
    {
      name: "a hot-seat match in progress",
      summary: HOT_SEAT_ROW,
      line: "In progress, White 1, Black 0",
    },
    {
      name: "a finished hot-seat match",
      summary: {
        ...HOT_SEAT_ROW,
        status: "finished",
        winner: "black",
        score: { white: 1, black: 3 },
        finishedAt: "2026-12-24T15:00:00Z",
      } satisfies MatchSummary,
      line: "Black won 3 to 1",
    },
  ])("says $line for $name", ({ summary, line }) => {
    expect(outcomeLine(summary)).toBe(line);
  });
});

describe("formatStarted", () => {
  it("writes the date and the time in the given time zone", () => {
    expect(formatStarted("2026-12-24T12:00:00Z", "UTC")).toBe("24 Dec 2026, 12:00");
    expect(formatStarted("2026-12-24T12:00:00Z", "Asia/Tokyo")).toBe(
      "24 Dec 2026, 21:00",
    );
  });

  it("writes the browser's own time zone when none is given", () => {
    expect(formatStarted("2026-12-24T12:00:00Z")).toMatch(
      /^2[345] Dec 2026, \d\d:\d\d$/,
    );
  });
});

describe("replayLinkLabel", () => {
  it("names the replay by the match's format, opponent and start", () => {
    expect(replayLinkLabel(LOST_ROW, "UTC")).toBe(
      "Replay the 5-point match against Random from 24 Dec 2026, 12:00",
    );
    expect(replayLinkLabel(HOT_SEAT_ROW, "UTC")).toBe(
      "Replay the 3-point match in hot-seat from 24 Dec 2026, 14:05",
    );
  });

  it("names the game room's link likewise", () => {
    expect(roomLinkLabel(HOT_SEAT_ROW, "UTC")).toBe(
      "Open the game room of the 3-point match in hot-seat from 24 Dec 2026, 14:05",
    );
  });
});
