import { describe, expect, it } from "vitest";

import { toTurnId, toUserId } from "../../shared/api";
import type {
  Decision,
  MatchEvent,
  MatchSettings,
  MatchState,
  Seats,
} from "../../shared/match";
import type { ConnectionStatus } from "../../shared/ws";
import {
  actionsOf,
  connectionText,
  crawfordText,
  decisionPrompt,
  describeEvent,
  matchTitle,
  outcomeText,
  scoreText,
} from "./game-room-text";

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

function decision(
  change: Partial<Omit<Decision, "kind">> & Pick<Decision, "kind">,
): Decision {
  const base = {
    turnId: toTurnId(4),
    side: "white" as const,
    actions: ["roll" as const],
    deadline: null,
  };
  return change.kind === "play"
    ? { ...base, ...change, kind: "play", graph: { nodes: [], plays: [] } }
    : { ...base, ...change, kind: change.kind };
}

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

describe("decisionPrompt", () => {
  it.each([
    {
      decision: decision({
        kind: "turn",
        actions: ["roll", "offer_double", "offer_resign"],
      }),
      prompt: "White to play: roll the dice, or double first.",
    },
    {
      decision: decision({
        kind: "turn",
        side: "black",
        actions: ["roll", "offer_resign"],
      }),
      prompt: "Black to play: roll the dice.",
    },
    {
      decision: decision({ kind: "play" }),
      prompt: "White to play: move the checkers, then confirm the play.",
    },
    {
      decision: decision({ kind: "double", actions: ["respond_double"] }),
      prompt: "White: Black doubles. Take or drop?",
    },
    {
      decision: decision({ kind: "resignation", actions: ["respond_resign"] }),
      prompt: "White: Black offers to resign a gammon. Accept or reject?",
    },
    {
      decision: decision({ kind: "next_game", actions: ["ready"] }),
      prompt: "White: ready for the next game?",
    },
  ])("asks: $prompt", ({ decision: pending, prompt }) => {
    expect(decisionPrompt(pending, state({ resignation: "gammon" }))).toBe(prompt);
  });

  it("asks about a resignation of unknown level", () => {
    const pending = decision({ kind: "resignation", actions: ["respond_resign"] });

    expect(decisionPrompt(pending, null)).toBe(
      "White: Black offers to resign. Accept or reject?",
    );
  });
});

describe("actionsOf", () => {
  it("offers a button per action, the play aside", () => {
    expect(
      actionsOf([
        "roll",
        "submit_play",
        "offer_double",
        "respond_double",
        "offer_resign",
        "respond_resign",
        "ready",
      ]),
    ).toEqual([
      { label: "Roll the dice", command: { type: "roll" } },
      { label: "Double", command: { type: "offer_double" } },
      {
        label: "Take the double",
        command: { type: "respond_double", response: "take" },
      },
      {
        label: "Drop the double",
        command: { type: "respond_double", response: "drop" },
      },
      {
        label: "Resign a single game",
        command: { type: "offer_resign", level: "single" },
      },
      { label: "Resign a gammon", command: { type: "offer_resign", level: "gammon" } },
      {
        label: "Resign a backgammon",
        command: { type: "offer_resign", level: "backgammon" },
      },
      {
        label: "Accept the resignation",
        command: { type: "respond_resign", accept: true },
      },
      {
        label: "Reject the resignation",
        command: { type: "respond_resign", accept: false },
      },
      { label: "Start the next game", command: { type: "ready" } },
    ]);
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

describe("connectionText", () => {
  it.each<{ readonly status: ConnectionStatus; readonly text: string }>([
    { status: { kind: "idle" }, text: "Not connected." },
    { status: { kind: "connecting", attempt: 0 }, text: "Connecting to the match…" },
    { status: { kind: "connecting", attempt: 2 }, text: "Reconnecting…" },
    { status: { kind: "open" }, text: "Connected." },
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
      text: "You are not playing in this match.",
    },
    {
      status: { kind: "refused", reason: "not-found" },
      text: "This match does not exist any more: the server may have restarted.",
    },
    {
      status: { kind: "refused", reason: "outdated" },
      text: "This page is out of date. Reload it to keep playing.",
    },
    {
      status: { kind: "refused", reason: "frame-too-large" },
      text: "The connection failed because of an error in this page. Reload it to keep playing.",
    },
  ])("says $text", ({ status, text }) => {
    expect(connectionText(status)).toBe(text);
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
