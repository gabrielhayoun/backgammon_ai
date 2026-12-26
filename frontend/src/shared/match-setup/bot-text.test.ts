import { describe, expect, it } from "vitest";

import type { BotRating, RatingsRun } from "../match";
import { difficultyName, ratingsNote, ratingText, signedPoints } from "./bot-text";

const RATING: BotRating = {
  fibs: 1459.4,
  played: 300,
  won: 150,
  vsPubEval: { games: 1000, pointsPerGame: 0.19, low: 0.12, high: 0.256 },
};

const RUN: RatingsRun = {
  asOf: "2026-12-25",
  matchLength: 5,
  matches: 1500,
  matchesPerPair: 100,
  cube: true,
};

describe("ratingText", () => {
  it("says the rating, its record and the results against PubEval", () => {
    expect(ratingText(RATING)).toBe(
      "Rating 1459 (won 150 of 300 rated matches). Against PubEval: +0.19 points a game (95% range +0.12 to +0.26).",
    );
  });

  it("writes a negative figure with a minus sign", () => {
    const text = ratingText({
      ...RATING,
      vsPubEval: { games: 1000, pointsPerGame: -0.8, low: -0.9, high: -0.704 },
    });

    expect(text).toContain(
      "\u22120.80 points a game (95% range \u22120.90 to \u22120.70)",
    );
  });

  it("stops at the record for a bot with no results against PubEval", () => {
    expect(ratingText({ ...RATING, vsPubEval: null })).toBe(
      "Rating 1459 (won 150 of 300 rated matches).",
    );
  });
});

describe("ratingsNote", () => {
  it("says what the ratings rest on", () => {
    expect(ratingsNote(RUN)).toBe(
      "Ratings compare these bots with each other only, never with people: each came from 5-point matches played with the doubling cube, every bot starting at 1500. The run of 2026-12-25 rated 1500 matches, 100 for each pair of bots.",
    );
  });

  it("says when the cube was off", () => {
    expect(ratingsNote({ ...RUN, cube: false })).toContain(
      "played without the doubling cube",
    );
  });
});

describe("difficultyName", () => {
  it.each([
    ["easy", "Easy"],
    ["medium", "Medium"],
    ["hard", "Hard"],
  ] as const)("names %s", (level, name) => {
    expect(difficultyName(level)).toBe(name);
  });
});

describe("signedPoints", () => {
  it.each([
    { value: 0.19, text: "+0.19" },
    { value: 0, text: "+0.00" },
    { value: -0.8, text: "\u22120.80" },
    { value: 0.256, text: "+0.26" },
  ])("writes $value as $text", ({ value, text }) => {
    expect(signedPoints(value)).toBe(text);
  });
});
