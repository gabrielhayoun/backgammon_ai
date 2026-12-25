import { describe, expect, it } from "vitest";

import { claudeCatalogue, ladderBot, ladderCatalogue } from "../../test/bot-catalogue";
import { toBotCatalogue } from "../../shared/match";
import {
  chosenSeats,
  type ExhibitionChoice,
  exhibitionReducer,
  FIRST_CHOICE,
  NO_BOT_ERROR,
  toStartExhibitionRequest,
} from "./exhibition-choice";

const LADDER = toBotCatalogue(ladderCatalogue());
const WITH_CLAUDE = toBotCatalogue(claudeCatalogue());

describe("exhibitionReducer", () => {
  it("chooses a bot for a side, and forgets that side's level", () => {
    const hard = exhibitionReducer(FIRST_CHOICE, {
      type: "choose-difficulty",
      side: "white",
      difficulty: "hard",
    });

    const next = exhibitionReducer(hard, {
      type: "choose-bot",
      side: "white",
      id: "bot-heuristic",
    });

    expect(next.white).toEqual({ id: "bot-heuristic", difficulty: null });
    expect(next.black).toEqual(FIRST_CHOICE.black);
  });

  it("chooses a level for one side only", () => {
    const next = exhibitionReducer(FIRST_CHOICE, {
      type: "choose-difficulty",
      side: "black",
      difficulty: "easy",
    });

    expect(next.black.difficulty).toBe("easy");
    expect(next.white.difficulty).toBeNull();
  });

  it("sets the format, the length and the Jacoby rule", () => {
    const money = exhibitionReducer(FIRST_CHOICE, {
      type: "choose-format",
      format: "money",
    });
    const length = exhibitionReducer(money, { type: "set-length", text: "7" });
    const jacoby = exhibitionReducer(length, { type: "set-jacoby", jacoby: true });

    expect(jacoby).toMatchObject({ format: "money", length: "7", jacoby: true });
  });
});

describe("chosenSeats", () => {
  it("gives White the first available bot and Black the second until chosen", () => {
    const seats = chosenSeats(FIRST_CHOICE, LADDER);

    expect(seats.white?.bot.id).toBe("bot-random");
    expect(seats.black?.bot.id).toBe("bot-heuristic");
  });

  it("keeps a chosen bot while it is available, with its level", () => {
    const choice: ExhibitionChoice = {
      ...FIRST_CHOICE,
      white: { id: "bot-claude-opus-5-5", difficulty: "easy" },
      black: { id: "bot-td-0ply", difficulty: null },
    };

    const seats = chosenSeats(choice, WITH_CLAUDE);

    expect(seats.white).toMatchObject({
      bot: { id: "bot-claude-opus-5-5" },
      difficulty: "easy",
    });
    expect(seats.black).toMatchObject({ bot: { id: "bot-td-0ply" }, difficulty: null });
  });

  it("uses the bot's default level when none is chosen or the chosen one is not offered", () => {
    const opus = { ...FIRST_CHOICE.white, id: "bot-claude-opus-5-5" };
    const stale = { id: "bot-random", difficulty: "hard" } as const;

    const seats = chosenSeats(
      { ...FIRST_CHOICE, white: opus, black: stale },
      WITH_CLAUDE,
    );

    expect(seats.white?.difficulty).toBe("hard");
    expect(seats.black?.difficulty).toBeNull();
  });

  it("gives way to the defaults when the chosen bot is gone or unavailable", () => {
    const wire = ladderCatalogue();
    const catalogue = toBotCatalogue({
      ...wire,
      bots: wire.bots.map((bot) =>
        bot.id === "bot-heuristic" ? { ...bot, available: false } : bot,
      ),
    });
    const choice: ExhibitionChoice = {
      ...FIRST_CHOICE,
      white: { id: "bot-heuristic", difficulty: null },
      black: { id: "bot-claude-opus-5-5", difficulty: null },
    };

    const seats = chosenSeats(choice, catalogue);

    expect(seats.white?.bot.id).toBe("bot-random");
    expect(seats.black?.bot.id).toBe("bot-td-0ply");
  });

  it("lets the only available bot play itself", () => {
    const catalogue = toBotCatalogue({
      ...ladderCatalogue(),
      bots: [ladderBot("bot-random", 1)],
    });

    const seats = chosenSeats(FIRST_CHOICE, catalogue);

    expect(seats.white?.bot.id).toBe("bot-random");
    expect(seats.black?.bot.id).toBe("bot-random");
  });

  it("has no seat before the catalogue is there, or when no bot is available", () => {
    const none = toBotCatalogue({
      ...ladderCatalogue(),
      bots: [ladderBot("bot-random", 1, { available: false })],
    });

    expect(chosenSeats(FIRST_CHOICE, null)).toEqual({ white: null, black: null });
    expect(chosenSeats(FIRST_CHOICE, none)).toEqual({ white: null, black: null });
  });
});

describe("toStartExhibitionRequest", () => {
  const seats = chosenSeats(
    {
      ...FIRST_CHOICE,
      white: { id: "bot-claude-opus-5-5", difficulty: "hard" },
      black: { id: "bot-td-1ply", difficulty: null },
    },
    WITH_CLAUDE,
  );

  it("writes both bots, the length and both levels, null where there are none", () => {
    expect(toStartExhibitionRequest({ ...FIRST_CHOICE, length: "3" }, seats)).toEqual({
      ok: true,
      request: {
        white: "bot-claude-opus-5-5",
        black: "bot-td-1ply",
        format: { type: "match", length: 3 },
        white_difficulty: "hard",
        black_difficulty: null,
      },
    });
  });

  it("writes a money game with its Jacoby rule, and ignores the length", () => {
    const choice = {
      ...FIRST_CHOICE,
      format: "money",
      length: "abc",
      jacoby: true,
    } as const;

    expect(toStartExhibitionRequest(choice, seats)).toMatchObject({
      ok: true,
      request: { format: { type: "money", jacoby: true } },
    });
  });

  it("says what to fix when the length is wrong", () => {
    expect(toStartExhibitionRequest({ ...FIRST_CHOICE, length: "0" }, seats)).toEqual({
      ok: false,
      error: "Choose a whole number of points from 1 to 64.",
    });
  });

  it("says what to fix when a seat is empty", () => {
    expect(
      toStartExhibitionRequest(FIRST_CHOICE, { white: seats.white, black: null }),
    ).toEqual({ ok: false, error: NO_BOT_ERROR });
  });
});
