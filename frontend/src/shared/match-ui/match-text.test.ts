import { describe, expect, it } from "vitest";

import { toUserId } from "../api";
import type { MatchEvent, MatchSettings, MatchState, Seats } from "../match";
import {
  crawfordText,
  describeEvent,
  formatName,
  matchTitle,
  outcomeText,
  scoreText,
} from "./match-text";

const ALICE = { id: toUserId("u-alice"), displayName: "Alice", kind: "guest" } as const;
const RANDOM = {
  id: toUserId("bot-random"),
  displayName: "Random",
  kind: "bot",
} as const;
const AGAINST_RANDOM: Seats = { white: ALICE, black: RANDOM };
const HOT_SEAT: Seats = { white: ALICE, black: ALICE };
const MATCH_TO_5: MatchSettings = {
  length: 5,
  crawford: true,
  jacoby: false,
  maxCube: 64,
  variant: "standard",
};
const MONEY: MatchSettings = { ...MATCH_TO_5, length: null, crawford: false };

function state(change: Partial<MatchState> = {}): MatchState {
  return {
    settings: MATCH_TO_5,
    phase: "turn_start",
    score: { white: 1, black: 3 },
    gameNumber: 2,
    crawford: "none",
    game: null,
    resignation: null,
    winner: null,
    ...change,
  };
}

describe("formatName", () => {
  it.each([
    { format: { length: 5, jacoby: false }, name: "5-point match" },
    { format: { length: null, jacoby: false }, name: "Money game" },
    { format: { length: null, jacoby: true }, name: "Money game with the Jacoby rule" },
  ])("names $name", ({ format, name }) => {
    expect(formatName(format)).toBe(name);
  });
});

describe("matchTitle", () => {
  it.each([
    {
      settings: MATCH_TO_5,
      seats: AGAINST_RANDOM,
      title: "5-point match: Alice (White) against Random (Black)",
    },
    {
      settings: MONEY,
      seats: AGAINST_RANDOM,
      title: "Money game: Alice (White) against Random (Black)",
    },
    {
      settings: { ...MONEY, jacoby: true },
      seats: HOT_SEAT,
      title: "Money game with the Jacoby rule, in hot-seat",
    },
    {
      settings: { ...MATCH_TO_5, length: 1 },
      seats: HOT_SEAT,
      title: "1-point match, in hot-seat",
    },
  ])("names the match: $title", ({ settings, seats, title }) => {
    expect(matchTitle(settings, seats)).toBe(title);
  });
});

describe("scoreText", () => {
  it("gives both scores, and the length of a match", () => {
    expect(scoreText(state())).toBe("Score: White 1, Black 3, playing to 5");
    expect(scoreText(state({ settings: MONEY }))).toBe("Score: White 1, Black 3");
  });

  it("leaves the Crawford game to its badge", () => {
    expect(scoreText(state({ crawford: "crawford" }))).toBe(
      "Score: White 1, Black 3, playing to 5",
    );
  });
});

describe("crawfordText", () => {
  it.each([
    { crawford: "crawford", text: "Crawford game: no doubling" },
    { crawford: "post_crawford", text: null },
    { crawford: "none", text: null },
  ] as const)("badges $crawford with $text", ({ crawford, text }) => {
    expect(crawfordText(state({ crawford }))).toBe(text);
  });
});

describe("describeEvent", () => {
  it.each<{ readonly event: MatchEvent; readonly text: string }>([
    {
      event: {
        type: "match_created",
        settings: MATCH_TO_5,
        white: ALICE.id,
        black: RANDOM.id,
      },
      text: "The match was created.",
    },
    {
      event: {
        type: "game_started",
        number: 3,
        score: { white: 0, black: 0 },
        crawford: "none",
      },
      text: "Game 3 started.",
    },
    {
      event: {
        type: "game_started",
        number: 4,
        score: { white: 4, black: 2 },
        crawford: "crawford",
      },
      text: "Game 4 started: the Crawford game.",
    },
    {
      event: { type: "opening_rolled", dice: [5, 2], opener: "white" },
      text: "Opening roll: White 5, Black 2. White moves first.",
    },
    {
      event: { type: "opening_rolled", dice: [4, 4], opener: null },
      text: "Opening roll: 4 and 4, a tie. Rolling again.",
    },
    {
      event: { type: "dice_rolled", side: "black", dice: [6, 1] },
      text: "Black rolled 6 and 1.",
    },
    {
      event: {
        type: "play_made",
        side: "white",
        moves: [
          { from: 13, to: 7, die: 6, hit: false },
          { from: 8, to: 7, die: 1, hit: false },
        ],
      },
      text: "White played 13/7 8/7.",
    },
    { event: { type: "turn_passed", side: "black" }, text: "Black cannot move." },
    { event: { type: "cube_offered", side: "white" }, text: "White doubles." },
    { event: { type: "cube_taken", side: "black" }, text: "Black takes the double." },
    { event: { type: "cube_dropped", side: "black" }, text: "Black drops the double." },
    {
      event: { type: "resign_offered", side: "white", level: "single" },
      text: "White offers to resign a single game.",
    },
    {
      event: { type: "resign_accepted", side: "black" },
      text: "Black accepts the resignation.",
    },
    {
      event: { type: "resign_rejected", side: "black" },
      text: "Black rejects the resignation.",
    },
    {
      event: { type: "game_won", winner: "black", level: "gammon", points: 4 },
      text: "Black wins a gammon: 4 points.",
    },
    {
      event: { type: "game_won", winner: "white", level: "single", points: 1 },
      text: "White wins the game: 1 point.",
    },
    { event: { type: "match_won", winner: "white" }, text: "White wins the match." },
    {
      event: { type: "match_forfeited", side: "black" },
      text: "Black forfeits the match.",
    },
  ])("says $text", ({ event, text }) => {
    expect(describeEvent(event)).toBe(text);
  });
});

describe("outcomeText", () => {
  it("names the match's winner and the final score", () => {
    expect(
      outcomeText(
        state({ phase: "match_over", winner: "black", score: { white: 2, black: 5 } }),
      ),
    ).toBe("Black won the match, 5 to 2.");
  });

  it("says nothing while the match goes on", () => {
    expect(outcomeText(state())).toBeNull();
  });
});
