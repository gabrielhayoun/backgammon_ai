import { describe, expect, it } from "vitest";

import { exhibition, finishedExhibition } from "../../test/arena-fixtures";
import { ApiError } from "../../shared/api";
import { toExhibition } from "../../shared/match";
import {
  describeStartFailure,
  exhibitionLabel,
  exhibitionStanding,
  formatStarted,
  isBotUnavailable,
  linkLabel,
  seatLabel,
  watchConnectionText,
} from "./arena-text";

const LIVE = toExhibition(exhibition());
const DONE = toExhibition(finishedExhibition());

const refused = (code: "LIMIT_REACHED" | "BOT_UNAVAILABLE" | "NOT_FOUND") =>
  new ApiError({ kind: "refused", code, message: code });

describe("seatLabel", () => {
  it("names the bot, with its level when it plays at one", () => {
    expect(seatLabel(LIVE.seats.white, "hard")).toBe("Claude Opus 5.5 (Hard)");
    expect(seatLabel(LIVE.seats.black, null)).toBe("TD 1-ply");
  });
});

describe("exhibitionLabel", () => {
  it("says the format, and who plays which side", () => {
    expect(exhibitionLabel(LIVE)).toBe(
      "3-point match: Claude Opus 5.5 (Hard) as White against TD 1-ply as Black",
    );
  });
});

describe("exhibitionStanding", () => {
  it("says the score while it is played, and the winner once it is over", () => {
    expect(exhibitionStanding(LIVE)).toBe("Score: White 1, Black 0");
    expect(exhibitionStanding(DONE)).toBe("Won by Black, 1 to 0");
  });
});

describe("linkLabel", () => {
  it("tells the lines apart: the action, the match and its start", () => {
    expect(linkLabel("Watch", LIVE, "UTC")).toBe(
      "Watch the 3-point match: Claude Opus 5.5 (Hard) as White against TD 1-ply as Black, started 25 Dec 2026, 18:00",
    );
    expect(linkLabel("Replay", DONE, "UTC")).toMatch(
      /^Replay the 1-point match: Random/,
    );
  });
});

describe("formatStarted", () => {
  it("writes the date and the time in the given zone", () => {
    expect(formatStarted("2026-12-25T18:00:00Z", "Europe/Paris")).toBe(
      "25 Dec 2026, 19:00",
    );
  });

  it("writes it in the browser's own zone when none is given", () => {
    expect(formatStarted("2026-12-25T18:00:00Z")).toMatch(/^25 Dec 2026, \d\d:\d\d$/);
  });
});

describe("describeStartFailure", () => {
  it("says what the arena's limits mean", () => {
    expect(describeStartFailure(refused("LIMIT_REACHED"))).toMatch(/arena is full/);
  });

  it("says that a bot is gone", () => {
    expect(describeStartFailure(refused("BOT_UNAVAILABLE"))).toMatch(
      /not available any more/,
    );
  });

  it("uses the page's usual words for any other failure", () => {
    expect(describeStartFailure(refused("NOT_FOUND"))).toMatch(/Not found/);
  });
});

describe("isBotUnavailable", () => {
  it("is true only for the refusal that says a bot is gone", () => {
    expect(isBotUnavailable(refused("BOT_UNAVAILABLE"))).toBe(true);
    expect(isBotUnavailable(refused("LIMIT_REACHED"))).toBe(false);
    expect(isBotUnavailable(new Error("boom"))).toBe(false);
  });
});

describe("watchConnectionText", () => {
  it.each([
    { status: { kind: "idle" }, text: "Not connected." },
    { status: { kind: "connecting", attempt: 0 }, text: "Connecting to the match…" },
    { status: { kind: "connecting", attempt: 2 }, text: "Reconnecting…" },
    { status: { kind: "open" }, text: "Connected: you see the match live." },
    {
      status: { kind: "waiting", attempt: 3, delayMs: 2000 },
      text: "Connection lost. Reconnecting (attempt 3)…",
    },
    {
      status: { kind: "renewing-session" },
      text: "Your session expired. Signing you in again…",
    },
    { status: { kind: "closed" }, text: "Disconnected." },
    {
      status: { kind: "refused", reason: "forbidden" },
      text: "This match cannot be watched: only matches between two bots, started from the arena, can.",
    },
    {
      status: { kind: "refused", reason: "not-found" },
      text: "This match does not exist any more: the server may have restarted.",
    },
    {
      status: { kind: "refused", reason: "limit-reached" },
      text: "Too many people are watching this match, or from your network. Try again in a minute.",
    },
    {
      status: { kind: "refused", reason: "outdated" },
      text: "This page is out of date. Reload it to keep watching.",
    },
    {
      status: { kind: "refused", reason: "frame-too-large" },
      text: "The connection failed because of an error in this page. Reload it to keep watching.",
    },
  ] as const)("says $text", ({ status, text }) => {
    expect(watchConnectionText(status)).toBe(text);
  });
});
