import { describe, expect, it } from "vitest";

import { CENTERED_CUBE, NO_DICE } from "../../domain/board";
import { positionOf } from "../../test/builders/board";
import { GUEST_ALICE, newMatchSnapshot } from "../../test/protocol-frames";
import { toUserId } from "../api";
import {
  boardViewOf,
  toMatchSnapshot,
  toUser,
  viewerOf,
  WireMappingError,
} from "./match-mapping";
import type { GameState, Seats } from "./match-types";

const ALICE = toUser(GUEST_ALICE);
const RANDOM = {
  id: toUserId("bot-random"),
  displayName: "Random",
  kind: "bot",
} as const;

describe("toUser and toMatchSnapshot", () => {
  it("map a user with a branded id and a display name", () => {
    expect(ALICE).toEqual({ id: "u-alice", displayName: "Alice", kind: "guest" });
  });

  it("map a new match's snapshot, between games and without a game", () => {
    const snapshot = toMatchSnapshot(newMatchSnapshot(1, "m-42"));

    expect(snapshot).toMatchObject({
      matchId: "m-42",
      seq: 1,
      seats: { white: ALICE, black: RANDOM },
      state: { phase: "game_over", gameNumber: 0, game: null, winner: null },
    });
  });

  it("names a field and its reason in a mapping error", () => {
    const error = new WireMappingError("state.game.board", "an impossible board");

    expect(error).toBeInstanceOf(RangeError);
    expect(error.message).toBe("state.game.board: an impossible board");
    expect(error.name).toBe("WireMappingError");
  });
});

describe("boardViewOf", () => {
  const game: GameState = {
    position: positionOf({ white: { 6: 15 }, black: { 6: 15 } }),
    turn: "black",
    cube: CENTERED_CUBE,
    dice: null,
    positionId: "4HPwATDgc/ABMA",
  };

  it("shows no dice before the roll", () => {
    expect(boardViewOf(game)).toEqual({
      position: game.position,
      dice: NO_DICE,
      cube: CENTERED_CUBE,
    });
  });

  it("draws rolled dice on the half of the side on turn", () => {
    expect(boardViewOf({ ...game, dice: [5, 2] }).dice).toEqual({
      kind: "rolled",
      roller: "black",
      values: [5, 2],
    });
  });
});

describe("viewerOf", () => {
  const againstRandom: Seats = { white: ALICE, black: RANDOM };
  const hotSeat: Seats = { white: ALICE, black: ALICE };

  it.each([
    { name: "White's player", seats: againstRandom, viewer: ALICE.id, side: "white" },
    { name: "Black's player", seats: againstRandom, viewer: RANDOM.id, side: "black" },
    { name: "a hot-seat player", seats: hotSeat, viewer: ALICE.id, side: "white" },
    {
      name: "someone without a seat",
      seats: againstRandom,
      viewer: toUserId("u-bob"),
      side: "white",
    },
  ])("puts $name's side at the bottom: $side", ({ seats, viewer, side }) => {
    expect(viewerOf(seats, viewer)).toBe(side);
  });
});
