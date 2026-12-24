import { describe, expect, expectTypeOf, it } from "vitest";

import { toCommandId, toPlayId, toTurnId } from "../api";
import { zClientMessage } from "../api/generated/zod.gen";
import { PROTOCOL_VERSION } from "../api/protocol-version";
import { helloMessage, toClientMessage } from "./client-messages";
import type { CommandType, GameCommand } from "./match-types";

const CMD_ID = toCommandId("01a2a7ec-2200-7000-8000-000000000001");
const TURN_ID = toTurnId(4);

describe("helloMessage", () => {
  it("says the protocol version and the last applied seq", () => {
    const hello = helloMessage(7);

    expect(hello).toEqual({
      type: "hello",
      protocol_version: PROTOCOL_VERSION,
      last_seq: 7,
    });
    expect(zClientMessage.safeParse(hello).success).toBe(true);
  });
});

describe("toClientMessage", () => {
  it("covers every command type of the contract", () => {
    expectTypeOf<GameCommand["type"]>().toEqualTypeOf<CommandType>();
  });

  it.each<{ readonly command: GameCommand; readonly fields: object }>([
    { command: { type: "roll" }, fields: {} },
    { command: { type: "submit_play", playId: toPlayId(5) }, fields: { play_id: 5 } },
    { command: { type: "offer_double" }, fields: {} },
    {
      command: { type: "respond_double", response: "drop" },
      fields: { response: "drop" },
    },
    { command: { type: "offer_resign", level: "gammon" }, fields: { level: "gammon" } },
    { command: { type: "respond_resign", accept: true }, fields: { accept: true } },
    { command: { type: "ready" }, fields: {} },
  ])("writes $command.type with its ids", ({ command, fields }) => {
    const message = toClientMessage(command, CMD_ID, TURN_ID);

    expect(message).toEqual({
      type: command.type,
      cmd_id: CMD_ID,
      turn_id: TURN_ID,
      ...fields,
    });
    expect(zClientMessage.safeParse(message).success).toBe(true);
  });
});
