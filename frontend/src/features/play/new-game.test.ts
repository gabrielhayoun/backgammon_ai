import { describe, expect, it } from "vitest";

import { claudeCatalogue, ladderBot, ladderCatalogue } from "../../test/bot-catalogue";
import { toBotCatalogue } from "../../shared/match";
import { DEFAULT_NEW_GAME } from "../../shared/preferences";
import {
  type ChosenOpponent,
  chosenOpponent,
  choiceFromPreferences,
  type NewGameChoice,
  newGameReducer,
  parseMatchLength,
  toCreateMatchRequest,
  toPreferences,
} from "./new-game";

const LADDER = toBotCatalogue(ladderCatalogue());
const WITH_CLAUDE = toBotCatalogue(claudeCatalogue());
const FIRST: NewGameChoice = choiceFromPreferences();

function bot(id: string, catalogue = WITH_CLAUDE) {
  const found = catalogue.bots.find((entry) => entry.id === id);
  if (found === undefined) {
    throw new Error(`No bot ${id} in the test catalogue.`);
  }
  return found;
}

describe("choiceFromPreferences", () => {
  it("starts a 5-point match with no opponent chosen", () => {
    expect(FIRST).toEqual({
      opponent: null,
      difficulty: null,
      format: "match",
      length: "5",
      jacoby: false,
    });
  });

  it("restores what the preferences remember, the length as the field's text", () => {
    expect(
      choiceFromPreferences({
        opponent: { kind: "bot", id: "bot-td-0ply" },
        difficulty: "easy",
        format: "money",
        length: 9,
        jacoby: true,
      }),
    ).toEqual({
      opponent: { kind: "bot", id: "bot-td-0ply" },
      difficulty: "easy",
      format: "money",
      length: "9",
      jacoby: true,
    });
  });
});

describe("newGameReducer", () => {
  it.each([
    {
      action: { type: "choose-bot", id: "bot-heuristic" },
      change: { opponent: { kind: "bot", id: "bot-heuristic" } },
    },
    {
      action: { type: "choose-hot-seat" },
      change: { opponent: { kind: "hot_seat" } },
    },
    {
      action: { type: "choose-difficulty", difficulty: "hard" },
      change: { difficulty: "hard" },
    },
    { action: { type: "choose-format", format: "money" }, change: { format: "money" } },
    { action: { type: "set-length", text: "13" }, change: { length: "13" } },
    { action: { type: "set-jacoby", jacoby: true }, change: { jacoby: true } },
  ] as const)("applies $action.type and nothing else", ({ action, change }) => {
    expect(newGameReducer(FIRST, action)).toEqual({ ...FIRST, ...change });
  });
});

describe("chosenOpponent", () => {
  it("is the first available bot until the guest chooses", () => {
    expect(chosenOpponent(FIRST, LADDER)).toEqual({
      kind: "bot",
      bot: bot("bot-random", LADDER),
      difficulty: null,
    });
  });

  it("keeps a bot the catalogue lists as available", () => {
    const choice = newGameReducer(FIRST, { type: "choose-bot", id: "bot-td-0ply" });

    expect(chosenOpponent(choice, LADDER)).toMatchObject({
      kind: "bot",
      bot: { id: "bot-td-0ply" },
    });
  });

  it("keeps hot-seat, with or without a catalogue", () => {
    const choice = newGameReducer(FIRST, { type: "choose-hot-seat" });

    expect(chosenOpponent(choice, LADDER)).toEqual({ kind: "hot_seat" });
    expect(chosenOpponent(choice, null)).toEqual({ kind: "hot_seat" });
  });

  it("falls back to the first available bot when the stored one is no longer listed", () => {
    const choice = newGameReducer(FIRST, {
      type: "choose-bot",
      id: "bot-claude-opus-5-5",
    });

    expect(chosenOpponent(choice, LADDER)).toMatchObject({ bot: { id: "bot-random" } });
  });

  it("skips a bot that is listed but not available, first or chosen", () => {
    const catalogue = toBotCatalogue({
      bots: [
        ladderBot("bot-a", 1, { available: false }),
        ladderBot("bot-b", 2),
        ladderBot("bot-c", 3, { available: false }),
      ],
      ratings_run: null,
    });
    const choice = newGameReducer(FIRST, { type: "choose-bot", id: "bot-c" });

    expect(chosenOpponent(FIRST, catalogue)).toMatchObject({ bot: { id: "bot-b" } });
    expect(chosenOpponent(choice, catalogue)).toMatchObject({ bot: { id: "bot-b" } });
  });

  it("is nothing without a catalogue, and with no bot available", () => {
    const none = toBotCatalogue({
      bots: [ladderBot("bot-a", 1, { available: false })],
      ratings_run: null,
    });

    expect(chosenOpponent(FIRST, null)).toBeNull();
    expect(chosenOpponent(FIRST, none)).toBeNull();
    expect(chosenOpponent(FIRST, { bots: [], run: null })).toBeNull();
  });

  describe("the level", () => {
    const opus = newGameReducer(FIRST, {
      type: "choose-bot",
      id: "bot-claude-opus-5-5",
    });
    const haiku = newGameReducer(FIRST, {
      type: "choose-bot",
      id: "bot-claude-haiku-5-5",
    });

    it("is the bot's default until a level is chosen", () => {
      expect(chosenOpponent(opus, WITH_CLAUDE)).toMatchObject({ difficulty: "hard" });
      expect(chosenOpponent(haiku, WITH_CLAUDE)).toMatchObject({
        difficulty: "medium",
      });
    });

    it("is the level chosen, when the bot offers it", () => {
      const easy = newGameReducer(opus, {
        type: "choose-difficulty",
        difficulty: "easy",
      });

      expect(chosenOpponent(easy, WITH_CLAUDE)).toMatchObject({ difficulty: "easy" });
    });

    it("is the default when the level remembered is not offered", () => {
      const catalogue = toBotCatalogue({
        bots: [
          {
            ...ladderBot("bot-a", 1),
            difficulties: ["easy", "medium"],
            default_difficulty: "medium",
          },
        ],
        ratings_run: null,
      });
      const hard = newGameReducer(FIRST, {
        type: "choose-difficulty",
        difficulty: "hard",
      });

      expect(chosenOpponent(hard, catalogue)).toMatchObject({ difficulty: "medium" });
    });

    it("is none for a bot without levels, whatever was remembered", () => {
      const hard = newGameReducer(FIRST, {
        type: "choose-difficulty",
        difficulty: "hard",
      });

      expect(chosenOpponent(hard, LADDER)).toMatchObject({ difficulty: null });
    });
  });
});

describe("toCreateMatchRequest", () => {
  const RANDOM: ChosenOpponent = {
    kind: "bot",
    bot: bot("bot-random"),
    difficulty: null,
  };
  const OPUS: ChosenOpponent = {
    kind: "bot",
    bot: bot("bot-claude-opus-5-5"),
    difficulty: "easy",
  };

  it.each([
    {
      name: "a 5-point match against a bot without levels",
      choice: FIRST,
      chosen: RANDOM,
      request: {
        opponent: "bot-random",
        format: { type: "match", length: 5 },
        difficulty: null,
      },
    },
    {
      name: "a match against a bot with levels, at the level in force",
      choice: { ...FIRST, length: "3" },
      chosen: OPUS,
      request: {
        opponent: "bot-claude-opus-5-5",
        format: { type: "match", length: 3 },
        difficulty: "easy",
      },
    },
    {
      name: "a 1-point match in hot-seat",
      choice: { ...FIRST, length: "1" },
      chosen: { kind: "hot_seat" },
      request: {
        opponent: "hot_seat",
        format: { type: "match", length: 1 },
        difficulty: null,
      },
    },
    {
      name: "a money game against a bot, without Jacoby",
      choice: { ...FIRST, format: "money", length: "not used" },
      chosen: RANDOM,
      request: {
        opponent: "bot-random",
        format: { type: "money", jacoby: false },
        difficulty: null,
      },
    },
    {
      name: "a money game with Jacoby against a bot with levels",
      choice: { ...FIRST, format: "money", jacoby: true },
      chosen: OPUS,
      request: {
        opponent: "bot-claude-opus-5-5",
        format: { type: "money", jacoby: true },
        difficulty: "easy",
      },
    },
    {
      name: "a money game in hot-seat, even after a level was chosen",
      choice: { ...FIRST, format: "money", difficulty: "hard" },
      chosen: { kind: "hot_seat" },
      request: {
        opponent: "hot_seat",
        format: { type: "money", jacoby: false },
        difficulty: null,
      },
    },
  ] as const)("asks for $name", ({ choice, chosen, request }) => {
    expect(toCreateMatchRequest(choice, chosen)).toEqual({ ok: true, request });
  });

  it("refuses a match whose length is not valid", () => {
    expect(toCreateMatchRequest({ ...FIRST, length: "65" }, RANDOM)).toEqual({
      ok: false,
      error: "Choose a whole number of points from 1 to 64.",
    });
  });
});

describe("toPreferences", () => {
  it("remembers the bot and the level in force, the format and the length", () => {
    const chosen: ChosenOpponent = {
      kind: "bot",
      bot: bot("bot-claude-haiku-5-5"),
      difficulty: "medium",
    };

    expect(toPreferences({ ...FIRST, length: "7", jacoby: true }, chosen)).toEqual({
      opponent: { kind: "bot", id: "bot-claude-haiku-5-5" },
      difficulty: "medium",
      format: "match",
      length: 7,
      jacoby: true,
    });
  });

  it("keeps the level remembered when the bot has none, and when it is hot-seat", () => {
    const choice = { ...FIRST, difficulty: "hard" } as const;
    const random: ChosenOpponent = {
      kind: "bot",
      bot: bot("bot-random"),
      difficulty: null,
    };

    expect(toPreferences(choice, random).difficulty).toBe("hard");
    expect(toPreferences(choice, { kind: "hot_seat" })).toMatchObject({
      opponent: { kind: "hot_seat" },
      difficulty: "hard",
    });
  });

  it("keeps the default length when a money game's field holds nonsense", () => {
    const choice = { ...FIRST, format: "money", length: "abc" } as const;

    expect(toPreferences(choice, { kind: "hot_seat" })).toMatchObject({
      format: "money",
      length: DEFAULT_NEW_GAME.length,
    });
  });
});

describe("parseMatchLength", () => {
  it.each([
    { text: "1", length: 1 },
    { text: " 13 ", length: 13 },
    { text: "64", length: 64 },
  ])("reads $text as $length", ({ text, length }) => {
    expect(parseMatchLength(text)).toEqual({ ok: true, length });
  });

  it.each(["0", "65", "2.5", "", "abc", "-3", "1e1"])("refuses %j", (text) => {
    expect(parseMatchLength(text).ok).toBe(false);
  });
});
