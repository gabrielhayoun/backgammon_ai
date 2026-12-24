import { describe, expect, it } from "vitest";
import type { z } from "zod";

import {
  zAckMessage,
  zDiceRolledEvent,
  zPlayGraphView,
  zServerMessage,
} from "./generated/zod.gen";
import { formatWireIssue, parseWire } from "./wire";

const ACK = {
  type: "ack",
  cmd_id: "01a29b0c-3c00-7a4e-8f21-3b6d9c0e5a17",
  duplicate: false,
} as const;

interface RefusedCase {
  readonly case: string;
  readonly schema: z.ZodType;
  readonly value: unknown;
  readonly path: string;
}

describe("parseWire", () => {
  it("returns a valid value, equal to what was read", () => {
    expect(parseWire(zServerMessage, ACK)).toEqual({ ok: true, value: ACK });
  });

  it("narrows a union by its type", () => {
    const result = parseWire(zServerMessage, ACK);

    expect(result.ok && result.value.type === "ack" && result.value.duplicate).toBe(
      false,
    );
  });

  it.each<RefusedCase>([
    {
      case: "a missing key",
      schema: zAckMessage,
      value: { type: "ack", duplicate: false },
      path: "cmd_id",
    },
    {
      case: "an unknown message type",
      schema: zServerMessage,
      value: { ...ACK, type: "teleport" },
      path: "type",
    },
    {
      case: "a die of 7",
      schema: zDiceRolledEvent,
      value: { type: "dice_rolled", side: "white", dice: [3, 7] },
      path: "dice[1]",
    },
    {
      case: "a die deep in a graph",
      schema: zPlayGraphView,
      value: {
        nodes: [{ id: 0, dice_left: [6, 9], play_id: null, edges: [] }],
        plays: [{ id: 0, moves: [] }],
      },
      path: "nodes[0].dice_left[1]",
    },
    {
      case: "something that is not an object",
      schema: zServerMessage,
      value: "ack",
      path: "value",
    },
  ])("refuses $case, naming the field", ({ schema, value, path }) => {
    const result = parseWire(schema, value);

    expect(result.ok).toBe(false);
    expect(result.ok ? [] : result.issues.map((issue) => issue.path)).toEqual([path]);
  });

  it("reports every faulty field with Zod's message", () => {
    const result = parseWire(zAckMessage, { type: "ack", cmd_id: 17, duplicate: "no" });

    expect(result).toEqual({
      ok: false,
      issues: [
        { path: "cmd_id", message: "Invalid input: expected string, received number" },
        {
          path: "duplicate",
          message: "Invalid input: expected boolean, received string",
        },
      ],
    });
  });
});

describe("formatWireIssue", () => {
  it("writes the path, then the message", () => {
    expect(formatWireIssue({ path: "dice[1]", message: "Invalid input" })).toBe(
      "dice[1]: Invalid input",
    );
  });
});
