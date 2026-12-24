import { describe, expect, it } from "vitest";

import { startMoveInput, moveInput, type MoveInputAction } from "../../domain/move";
import { toUserId } from "../../shared/api";
import { type Seats, toUser } from "../../shared/match";
import { playGraph } from "../../test/play-graphs";
import { GUEST_ALICE } from "../../test/protocol-frames";
import { describeInput, diceLeftText } from "./move-input-text";
import { isHotSeat, viewerFor } from "./room-view";
import { shortcutOf } from "./shortcuts";

const ALICE = toUser(GUEST_ALICE);
const RANDOM = {
  id: toUserId("bot-random"),
  displayName: "Random",
  kind: "bot",
} as const;
const AGAINST_RANDOM: Seats = { white: ALICE, black: RANDOM };
const HOT_SEAT: Seats = { white: ALICE, black: ALICE };

describe("isHotSeat and viewerFor", () => {
  it("tells a hot-seat match from a match against another player", () => {
    expect(isHotSeat(HOT_SEAT)).toBe(true);
    expect(isHotSeat(AGAINST_RANDOM)).toBe(false);
  });

  it.each([
    {
      case: "my seat against Random",
      seats: AGAINST_RANDOM,
      decision: "black",
      turn: "black",
      viewer: "white",
    },
    {
      case: "the side that decides, in hot-seat",
      seats: HOT_SEAT,
      decision: "black",
      turn: "white",
      viewer: "black",
    },
    {
      case: "the side on turn between decisions",
      seats: HOT_SEAT,
      decision: null,
      turn: "black",
      viewer: "black",
    },
    {
      case: "White before any game",
      seats: HOT_SEAT,
      decision: null,
      turn: null,
      viewer: "white",
    },
    {
      case: "White before the seats are known",
      seats: null,
      decision: null,
      turn: null,
      viewer: "white",
    },
  ] as const)("turns the board to $case", ({ seats, decision, turn, viewer }) => {
    expect(viewerFor(seats, ALICE.id, decision, turn)).toBe(viewer);
  });
});

describe("shortcutOf", () => {
  const press = (key: string, more: Partial<KeyboardEventInit> = {}) =>
    new KeyboardEvent("keydown", { key, ...more });

  it.each([
    ["r", "roll"],
    ["R", "roll"],
    ["d", "double"],
    ["u", "undo"],
    ["c", "confirm"],
    ["q", "resign"],
    ["n", "notation"],
    ["Escape", "cancel"],
  ])("reads %s as %s", (key, shortcut) => {
    expect(shortcutOf(press(key))).toBe(shortcut);
  });

  it.each([
    { case: "another key", event: press("x") },
    { case: "with Control", event: press("r", { ctrlKey: true }) },
    { case: "with Meta", event: press("r", { metaKey: true }) },
    { case: "with Alt", event: press("r", { altKey: true }) },
    { case: "held down", event: press("r", { repeat: true }) },
  ])("ignores $case", ({ event }) => {
    expect(shortcutOf(event)).toBeUndefined();
  });

  it.each(["input", "textarea", "select"])("leaves keys typed in a %s alone", (tag) => {
    const field = document.createElement(tag);
    const event = press("r");
    Object.defineProperty(event, "target", { value: field });

    expect(shortcutOf(event)).toBeUndefined();
  });
});

describe("describeInput", () => {
  function after(id: string, ...actions: readonly MoveInputAction[]) {
    return actions.reduce(moveInput, startMoveInput(playGraph(id).graph));
  }
  const press = (pip: number | null): MoveInputAction => ({ type: "press", pip });

  it.each([
    { case: "a fresh turn", state: after("opening-6-1"), text: "" },
    {
      case: "a selection",
      state: after("opening-6-1", press(13)),
      text: "Point 13 picked up: it can go to point 7 or point 6.",
    },
    {
      case: "a checker on the bar",
      state: after("black-bar-enter-with-a-hit", press(25)),
      text: "The bar picked up: it can go to point 24, point 21 or point 20.",
    },
    {
      case: "a put-back",
      state: after("opening-6-1", press(13), press(13)),
      text: "Checker put back.",
    },
    {
      case: "a move",
      state: after("opening-6-1", press(13), press(7)),
      text: "Moved 13/7. To play: 1.",
    },
    {
      case: "a move and its forced rest",
      state: after("black-bar-enter-with-a-hit", press(25), press(21)),
      text: "Moved bar/21*. Forced: 21/20. The play is complete: confirm it, or undo.",
    },
    {
      case: "forced moves",
      state: after("maximum-dice-avoid-the-dead-end"),
      text: "Forced: 13/8 9/3. The play is complete: confirm it, or undo.",
    },
    {
      case: "a choice",
      state: after("hit-or-not", press(13), press(7)),
      text: "Point 13 to point 7 can be played more than one way: choose one.",
    },
    {
      case: "an undo",
      state: after("opening-6-1", press(13), press(7), { type: "undo" }),
      text: "Undone: 13/7. To play: 6 and 1.",
    },
    {
      case: "a point without a move",
      state: after("opening-6-1", press(5)),
      text: "No checker can move from point 5.",
    },
    {
      case: "the other tray",
      state: after("opening-6-1", press(null)),
      text: "No checker can move from there.",
    },
    {
      case: "a wrong destination",
      state: after("opening-6-1", press(13), press(20)),
      text: "That checker cannot go to point 20: it was put back.",
    },
    {
      case: "a wrong tray",
      state: after("opening-6-1", press(13), press(null)),
      text: "That checker cannot go there: it was put back.",
    },
    {
      case: "bearing off",
      state: after("last-checker-one-or-two-dice", { type: "undo" }),
      text: "Forced: 5/off. The play is complete: confirm it, or undo.",
    },
  ])("says $case", ({ state, text }) => {
    expect(describeInput(state)).toBe(text);
  });

  it("names destinations off the board", () => {
    const state = after("opening-6-1");
    const selected = {
      ...state,
      kind: "selected" as const,
      source: 3,
      outcome: { kind: "selected" as const, source: 3, destinations: [0] },
    };

    expect(describeInput(selected)).toBe("Point 3 picked up: it can go off the board.");
  });
});

describe("diceLeftText", () => {
  it.each([
    { dice: [6, 1], text: "To play: 6 and 1." },
    { dice: [3, 3, 3], text: "To play: 3, 3 and 3." },
    { dice: [2], text: "To play: 2." },
    { dice: [], text: "The play is complete: confirm it, or undo." },
  ] as const)("says $text", ({ dice, text }) => {
    expect(diceLeftText(dice)).toBe(text);
  });
});
