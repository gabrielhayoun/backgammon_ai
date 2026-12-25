import { describe, expect, it } from "vitest";
import type { z } from "zod";

import {
  PROTOCOL_FIXTURES,
  type ProtocolFixture,
} from "../../fixtures/protocol-fixtures";
import { readAt, removeAt, replaceAt } from "../../test/json";
import {
  zBotCatalogue,
  zBotClientMessage,
  zBotDecisions,
  zBotMatchDetail,
  zBotMatches,
  zBotMatchRequest,
  zBotServerMessage,
  zClientMessage,
  zCommandMessage,
  zCreateMatchRequest,
  zDecisionRequiredMessage,
  zErrorResponse,
  zExhibitions,
  zExhibitionSummary,
  zHealthResponse,
  zMatchEvent,
  zMatchHistory,
  zMatchReplay,
  zMatchSnapshot,
  zServerMessage,
  zStartExhibitionRequest,
  zSubmitPlayMessage,
  zUserView,
  zWatcherMessage,
} from "./generated/zod.gen";
import { parseWire, type WireParseResult } from "./wire";
import { toCommandId, toMatchId, toPlayId, toTurnId, toUserId } from "./wire-ids";

// The golden protocol fixtures (BG-19), which pytest reads with the protocol's models,
// read here with the Zod schemas generated from the contract (BG-25, ADR-006).

/** The schemas a fixture may name, by the names the contract gives them. */
const SCHEMAS: ReadonlyMap<string, z.ZodType> = new Map<string, z.ZodType>([
  ["ClientMessage", zClientMessage],
  ["ServerMessage", zServerMessage],
  ["MatchEvent", zMatchEvent],
  ["CreateMatchRequest", zCreateMatchRequest],
  ["MatchSnapshot", zMatchSnapshot],
  ["MatchReplay", zMatchReplay],
  ["MatchHistory", zMatchHistory],
  ["UserView", zUserView],
  ["HealthResponse", zHealthResponse],
  ["ErrorResponse", zErrorResponse],
  // The Bot API's messages and bodies (BG-50): the browser never sends or reads
  // them, but the contract it is generated from holds them.
  ["CommandMessage", zCommandMessage],
  ["BotClientMessage", zBotClientMessage],
  ["BotServerMessage", zBotServerMessage],
  ["BotDecisions", zBotDecisions],
  ["BotMatchRequest", zBotMatchRequest],
  ["BotMatches", zBotMatches],
  ["BotMatchDetail", zBotMatchDetail],
  // The built-in bot catalogue (BG-63), which the bot picker reads (BG-68).
  ["BotCatalogue", zBotCatalogue],
  // The arena (BG-67): the watcher's messages and the exhibitions' bodies, which the
  // arena and watch pages read (BG-71).
  ["WatcherMessage", zWatcherMessage],
  ["StartExhibitionRequest", zStartExhibitionRequest],
  ["ExhibitionSummary", zExhibitionSummary],
  ["Exhibitions", zExhibitions],
]);

const FIXTURES = PROTOCOL_FIXTURES.fixtures;

function fixture(id: string): ProtocolFixture {
  const found = FIXTURES.find((candidate) => candidate.id === id);
  if (found === undefined) {
    throw new Error(`No protocol fixture has the id "${id}".`);
  }
  return found;
}

function parseAs(schemaName: string, value: unknown): WireParseResult<unknown> {
  const schema = SCHEMAS.get(schemaName);
  if (schema === undefined) {
    throw new Error(`No generated schema is named "${schemaName}".`);
  }
  return parseWire(schema, value);
}

function parseFixtureValue(id: string, value: unknown): WireParseResult<unknown> {
  return parseAs(fixture(id).schema, value);
}

function typesOf(values: readonly unknown[], path: readonly string[]): Set<unknown> {
  return new Set(values.map((value) => readAt(value, path)));
}

function valuesOf(schemaName: string): readonly unknown[] {
  return FIXTURES.filter((candidate) => candidate.schema === schemaName).map(
    (candidate) => candidate.value,
  );
}

describe("the golden protocol fixtures", () => {
  it("speak the protocol version the generated hello accepts", () => {
    expect(PROTOCOL_FIXTURES.protocol_version).toBe(2);
    expect(
      parseWire(zClientMessage, {
        type: "hello",
        protocol_version: PROTOCOL_FIXTURES.protocol_version,
        last_seq: 0,
      }).ok,
    ).toBe(true);
  });

  it("each name a schema the contract defines", () => {
    expect(FIXTURES.filter((candidate) => !SCHEMAS.has(candidate.schema))).toEqual([]);
  });

  it.each(FIXTURES)(
    "$id parses with its schema, losing nothing",
    ({ schema, value }) => {
      expect(parseAs(schema, value)).toEqual({ ok: true, value });
    },
  );

  it("hold every client message type the generated union knows", () => {
    const known = new Set(
      zClientMessage.options.map((option) => option.shape.type.value),
    );

    expect(typesOf(valuesOf("ClientMessage"), ["type"])).toEqual(known);
  });

  it("hold every server message type the generated union knows", () => {
    const known = new Set(
      zServerMessage.options.map((option) => option.shape.type.value),
    );

    expect(typesOf(valuesOf("ServerMessage"), ["type"])).toEqual(known);
  });

  it("hold every match event the generated union knows", () => {
    const known = new Set(zMatchEvent.options.map((option) => option.shape.type.value));
    const events = valuesOf("ServerMessage").filter(
      (value) => readAt(value, ["type"]) === "event",
    );

    expect(typesOf(events, ["event", "type"])).toEqual(known);
  });

  it("carry ids that map to their branded types", () => {
    const snapshot = zMatchSnapshot.parse(fixture("match-snapshot-new-match").value);
    const play = zSubmitPlayMessage.parse(fixture("submit-play").value);
    const decision = zDecisionRequiredMessage.parse(fixture("decision-play").value);
    const plays = decision.graph?.plays ?? [];

    expect([
      toMatchId(snapshot.match_id),
      toUserId(snapshot.seats.white.id),
      toUserId(snapshot.seats.black.id),
      toCommandId(play.cmd_id),
      toTurnId(play.turn_id),
      toPlayId(play.play_id),
      toTurnId(decision.turn_id),
    ]).toEqual([
      "m-01a2a7ec",
      "u-alice",
      "bot-random",
      "01a2a7ec-2200-7000-8000-000000000001",
      4,
      5,
      4,
    ]);
    expect(plays.map((candidate) => toPlayId(candidate.id))).toEqual(
      plays.map((_candidate, index) => index),
    );
    expect(plays.length).toBeGreaterThan(1);
  });
});

describe("a broken copy of a fixture", () => {
  it.each([
    {
      case: "an unknown message type",
      id: "ack",
      change: (value: unknown) => replaceAt(value, ["type"], "teleport"),
      path: "type",
    },
    {
      case: "a missing key",
      id: "ack",
      change: (value: unknown) => removeAt(value, ["cmd_id"]),
      path: "cmd_id",
    },
    {
      case: "null where the contract allows none",
      id: "submit-play",
      change: (value: unknown) => replaceAt(value, ["turn_id"], null),
      path: "turn_id",
    },
    {
      case: "a string for a number",
      id: "submit-play",
      change: (value: unknown) => replaceAt(value, ["play_id"], "5"),
      path: "play_id",
    },
    {
      case: "a fraction for an integer",
      id: "submit-play",
      change: (value: unknown) => replaceAt(value, ["turn_id"], 4.5),
      path: "turn_id",
    },
    {
      case: "a die of 7",
      id: "event-dice-rolled",
      change: (value: unknown) => replaceAt(value, ["event", "dice", 1], 7),
      path: "event.dice[1]",
    },
    {
      case: "a pair of dice with one die",
      id: "event-dice-rolled",
      change: (value: unknown) => replaceAt(value, ["event", "dice"], [5]),
      path: "event.dice",
    },
    {
      case: "an unknown side",
      id: "event-dice-rolled",
      change: (value: unknown) => replaceAt(value, ["event", "side"], "red"),
      path: "event.side",
    },
    {
      case: "a seq of 0",
      id: "event-dice-rolled",
      change: (value: unknown) => replaceAt(value, ["seq"], 0),
      path: "seq",
    },
    {
      case: "a match length of 0",
      id: "create-match-against-random",
      change: (value: unknown) => replaceAt(value, ["format", "length"], 0),
      path: "format.length",
    },
    {
      case: "a version 4 command id",
      id: "ack",
      change: (value: unknown) =>
        replaceAt(value, ["cmd_id"], "0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10"),
      path: "cmd_id",
    },
    {
      case: "an upper-case command id",
      id: "ack",
      change: (value: unknown) =>
        replaceAt(value, ["cmd_id"], "01A2A7EC-2200-7000-8000-000000000004"),
      path: "cmd_id",
    },
    {
      case: "a match id with a space",
      id: "match-snapshot-new-match",
      change: (value: unknown) => replaceAt(value, ["match_id"], "m 01a2a7ec"),
      path: "match_id",
    },
    {
      case: "a deadline without a time zone",
      id: "decision-play",
      change: (value: unknown) => replaceAt(value, ["deadline"], "2026-12-24T12:01:00"),
      path: "deadline",
    },
  ])("with $case is refused at $path", ({ id, change, path }) => {
    const result = parseFixtureValue(id, change(fixture(id).value));

    expect(result.ok).toBe(false);
    expect(result.ok ? [] : result.issues.map((issue) => issue.path)).toContain(path);
  });

  it.each([
    {
      case: "a deadline with an offset",
      id: "decision-play",
      change: (value: unknown) =>
        replaceAt(value, ["deadline"], "2026-12-24T13:01:00+01:00"),
    },
    {
      case: "an error without a command id",
      id: "error-stale-turn",
      change: (value: unknown) => replaceAt(value, ["cmd_id"], null),
    },
  ])("with $case still parses", ({ id, change }) => {
    const changed = change(fixture(id).value);

    expect(parseFixtureValue(id, changed)).toEqual({ ok: true, value: changed });
  });

  it("with an unknown field parses, without that field (a tolerant reader)", () => {
    const ack = fixture("ack").value;

    expect(parseFixtureValue("ack", replaceAt(ack, ["extra"], 1))).toEqual({
      ok: true,
      value: ack,
    });
  });
});
