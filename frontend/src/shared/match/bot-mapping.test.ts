import { describe, expect, it } from "vitest";

import {
  claudeCatalogue,
  ladderBot,
  ladderCatalogue,
  leveledBot,
  rating,
} from "../../test/bot-catalogue";
import { toBotCatalogue } from "./bot-mapping";
import { WireMappingError } from "./match-mapping";

describe("toBotCatalogue", () => {
  it("maps the ladder in the server's order, with ratings and the run", () => {
    const catalogue = toBotCatalogue(ladderCatalogue());

    expect(catalogue.bots.map((bot) => bot.id)).toEqual([
      "bot-random",
      "bot-heuristic",
      "bot-td-0ply",
      "bot-td-1ply",
    ]);
    expect(catalogue.bots[0]).toEqual({
      id: "bot-random",
      name: "Random",
      summary: "Plays a random legal play. Never doubles.",
      rung: 1,
      available: true,
      difficulties: [],
      defaultDifficulty: null,
      commentary: "none",
      rating: {
        fibs: 1264,
        played: 300,
        won: 12,
        vsPubEval: { games: 1000, pointsPerGame: -0.8, low: -0.9, high: -0.7 },
      },
    });
    expect(catalogue.bots[3]?.rating).toBeNull();
    expect(catalogue.run).toEqual({
      asOf: "2026-12-25",
      matchLength: 5,
      matches: 1500,
      matchesPerPair: 100,
      cube: true,
    });
  });

  it("maps how each bot talks about its plays, from the server's field", () => {
    const catalogue = toBotCatalogue(claudeCatalogue());

    expect(
      Object.fromEntries(catalogue.bots.map((bot) => [bot.id, bot.commentary])),
    ).toMatchObject({
      "bot-random": "none",
      "bot-td-0ply": "analysis",
      "bot-claude-opus-5-5": "comment",
    });
  });

  it("maps a rating with no results against PubEval", () => {
    const bot = toBotCatalogue({
      bots: [ladderBot("bot-a", 1, { rating: rating(1459, 300, 150, null) })],
      ratings_run: null,
    }).bots[0];

    expect(bot?.rating).toEqual({ fibs: 1459, played: 300, won: 150, vsPubEval: null });
  });

  it("maps the levels of a bot that has them, and the absence of a report", () => {
    const wire = claudeCatalogue();
    const catalogue = toBotCatalogue({ ...wire, ratings_run: null });
    const opus = catalogue.bots.at(-1);

    expect(opus).toMatchObject({
      id: "bot-claude-opus-5-5",
      difficulties: ["easy", "medium", "hard"],
      defaultDifficulty: "hard",
    });
    expect(catalogue.run).toBeNull();
  });

  it("keeps a bot that is not available, listed", () => {
    const { bots } = toBotCatalogue({
      bots: [ladderBot("bot-a", 1, { available: false })],
      ratings_run: null,
    });

    expect(bots[0]?.available).toBe(false);
  });

  it.each([
    {
      name: "an id listed twice",
      bots: [ladderBot("bot-a", 1), ladderBot("bot-a", 2)],
      path: "bots[1].id",
    },
    {
      name: "rungs out of order",
      bots: [ladderBot("bot-a", 2), ladderBot("bot-b", 1)],
      path: "bots[1].rung",
    },
    {
      name: "a level default on a bot without levels",
      bots: [ladderBot("bot-a", 1, { default_difficulty: "easy" })],
      path: "bots[0].default_difficulty",
    },
    {
      name: "levels without a default",
      bots: [leveledBot("bot-a", 1, { default_difficulty: null })],
      path: "bots[0].default_difficulty",
    },
    {
      name: "a default that is not offered",
      bots: [
        leveledBot("bot-a", 1, {
          difficulties: ["easy", "medium"],
          default_difficulty: "hard",
        }),
      ],
      path: "bots[0].default_difficulty",
    },
  ])("refuses $name", ({ bots, path }) => {
    expect(() => toBotCatalogue({ bots, ratings_run: null })).toThrow(
      expect.objectContaining({ name: "WireMappingError", path }) as WireMappingError,
    );
  });
});
