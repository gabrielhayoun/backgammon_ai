import { describe, expect, it } from "vitest";

import { toTurnId } from "../../shared/api";
import type { Decision, MatchSettings, MatchState } from "../../shared/match";
import type { ConnectionStatus } from "../../shared/ws";
import { actionsOf, connectionText, decisionPrompt } from "./game-room-text";

const MATCH_TO_5: MatchSettings = {
  length: 5,
  crawford: true,
  jacoby: false,
  maxCube: 64,
  variant: "standard",
};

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
      status: { kind: "refused", reason: "limit-reached" },
      text: "The server has too many connections for now. Try again in a minute.",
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
