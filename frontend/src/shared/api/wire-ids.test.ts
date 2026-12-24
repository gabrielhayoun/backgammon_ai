import { describe, expect, it } from "vitest";

import {
  isCommandId,
  isMatchId,
  isPlayId,
  isTurnId,
  isUserId,
  toCommandId,
  toMatchId,
  toPlayId,
  toTurnId,
  toUserId,
} from "./wire-ids";

const COMMAND_ID = "01a2a7ec-2200-7000-8000-000000000004";

describe.each([
  { kind: "match id", is: isMatchId, valid: ["m-01a2a7ec", "A_z-9", "x".repeat(64)] },
  { kind: "user id", is: isUserId, valid: ["u-alice", "bot-random"] },
])("a $kind", ({ is, valid }) => {
  it.each(valid)("accepts %j", (value) => {
    expect(is(value)).toBe(true);
  });

  it.each(["", "has space", "slash/inside", "é", "x".repeat(65), 17, null, undefined])(
    "refuses %j",
    (value) => {
      expect(is(value)).toBe(false);
    },
  );
});

describe("a command id", () => {
  it("accepts a lower-case UUIDv7", () => {
    expect(isCommandId(COMMAND_ID)).toBe(true);
  });

  it.each([
    "0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10",
    COMMAND_ID.toUpperCase(),
    "01a2a7ec22007000800000000000000a",
    "01a2a7ec-2200-7000-c000-000000000004",
    "",
    7,
  ])("refuses %j", (value) => {
    expect(isCommandId(value)).toBe(false);
  });
});

describe.each([
  { kind: "turn id", is: isTurnId },
  { kind: "play id", is: isPlayId },
])("a $kind", ({ is }) => {
  it.each([0, 4, 1_000_000])("accepts %j", (value) => {
    expect(is(value)).toBe(true);
  });

  it.each([-1, 1.5, Number.NaN, Number.POSITIVE_INFINITY, "4", null])(
    "refuses %j",
    (value) => {
      expect(is(value)).toBe(false);
    },
  );
});

describe("the mappers", () => {
  it("brand a valid value, unchanged", () => {
    expect([
      toMatchId("m-01a2a7ec"),
      toUserId("u-alice"),
      toCommandId(COMMAND_ID),
      toTurnId(4),
      toPlayId(5),
    ]).toEqual(["m-01a2a7ec", "u-alice", COMMAND_ID, 4, 5]);
  });

  it.each([
    { kind: "match id", map: () => toMatchId("has space"), shown: '"has space"' },
    { kind: "user id", map: () => toUserId(""), shown: '""' },
    { kind: "command id", map: () => toCommandId("nope"), shown: '"nope"' },
    { kind: "turn id", map: () => toTurnId(-1), shown: "-1" },
    { kind: "play id", map: () => toPlayId(1.5), shown: "1.5" },
  ])("throw a RangeError naming a bad $kind", ({ kind, map, shown }) => {
    expect(map).toThrow(RangeError);
    expect(map).toThrow(`Not a valid ${kind}: ${shown}.`);
  });
});
