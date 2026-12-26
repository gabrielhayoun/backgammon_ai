import { describe, expect, it } from "vitest";

import { welcomeFrame } from "../../test/arena-fixtures";
import {
  commentedEvent,
  commentedSnapshot,
  noticeLine,
  wireLine,
} from "../../test/commentary";
import { replaceAt } from "../../test/json";
import {
  decisionFrame,
  eventFrame,
  fixtureValue,
  SERVER_MESSAGE_FIXTURE_IDS,
  serverFixture,
  snapshotFrame,
} from "../../test/protocol-frames";
import { parseServerFrame, parseWatcherFrame } from "./server-frame";

function parseFixture(id: string) {
  return parseServerFrame(JSON.stringify(fixtureValue(id)));
}

function parsedMessage(frame: unknown) {
  const result = parseServerFrame(JSON.stringify(frame));
  if (!result.ok) {
    throw new Error(`Expected a valid frame, got ${JSON.stringify(result.issues)}`);
  }
  return result.message;
}

describe("parseServerFrame on the golden fixtures", () => {
  it.each(SERVER_MESSAGE_FIXTURE_IDS)("reads %s", (id) => {
    const result = parseFixture(id);

    expect(result.ok).toBe(true);
  });

  it("maps a snapshot to domain names, brands and board values", () => {
    const message = parsedMessage(fixtureValue("snapshot-after-a-taken-double"));

    expect(message).toEqual({
      type: "snapshot",
      commentary: [],
      snapshot: {
        matchId: "m-01a2a7ec",
        seq: 7,
        seats: {
          white: { id: "u-alice", displayName: "Alice", kind: "guest" },
          black: { id: "bot-random", displayName: "Random", kind: "bot" },
        },
        state: {
          settings: {
            length: 5,
            crawford: true,
            jacoby: false,
            maxCube: 64,
            variant: "standard",
          },
          phase: "turn_start",
          score: { white: 0, black: 0 },
          gameNumber: 1,
          crawford: "none",
          game: {
            position: {
              white: [
                0, 0, 0, 0, 0, 0, 5, 2, 2, 0, 0, 0, 0, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                2, 0,
              ],
              black: [
                0, 0, 0, 0, 0, 0, 5, 0, 3, 0, 0, 0, 0, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                2, 0,
              ],
            },
            turn: "black",
            cube: { value: 2, owner: "white" },
            dice: null,
            positionId: "4NvgATDgc/ABMA",
          },
          resignation: null,
          winner: null,
        },
      },
    });
  });

  it("maps an event with its seq, its event and the match after it", () => {
    const message = parsedMessage(fixtureValue("event-play-made"));

    expect(message).toMatchObject({
      type: "event",
      seq: 5,
      event: {
        type: "play_made",
        side: "white",
        moves: [
          { from: 13, to: 7, die: 6, hit: false },
          { from: 8, to: 7, die: 1, hit: false },
        ],
      },
      state: { phase: "turn_start", gameNumber: 1 },
    });
  });

  it("maps the match's creation with its settings and seat ids", () => {
    const message = parsedMessage(fixtureValue("event-match-created"));

    expect(message).toMatchObject({
      type: "event",
      event: {
        type: "match_created",
        settings: { length: 5, maxCube: 64, jacoby: false },
        white: "u-alice",
        black: "bot-random",
      },
      state: { game: null, gameNumber: 0 },
    });
  });

  it.each([
    {
      id: "event-opening-tie",
      event: { type: "opening_rolled", dice: [4, 4], opener: null },
    },
    {
      id: "event-game-won",
      event: { type: "game_won", winner: "black", level: "gammon", points: 4 },
    },
    { id: "event-turn-passed", event: { type: "turn_passed", side: "white" } },
    { id: "event-match-won", event: { type: "match_won" } },
    { id: "event-resign-offered", event: { type: "resign_offered" } },
    { id: "event-game-started", event: { type: "game_started", number: 1 } },
    { id: "event-dice-rolled", event: { type: "dice_rolled" } },
  ])("maps the event of $id", ({ id, event }) => {
    expect(parsedMessage(fixtureValue(id))).toMatchObject({ type: "event", event });
  });

  it("maps a play decision with its graph", () => {
    const message = parsedMessage(fixtureValue("decision-play"));

    expect(message.type).toBe("decision_required");
    if (message.type !== "decision_required" || message.decision.kind !== "play") {
      throw new Error("Expected a play decision.");
    }
    const { decision } = message;
    expect(decision).toMatchObject({
      turnId: 4,
      side: "white",
      kind: "play",
      actions: ["submit_play", "offer_resign"],
      deadline: "2026-12-24T12:01:00Z",
    });
    expect(decision.graph.nodes[0]).toMatchObject({
      id: 0,
      diceLeft: [6, 1],
      playId: null,
    });
    expect(decision.graph.nodes[0]?.edges[0]).toEqual({
      from: 24,
      to: 18,
      die: 6,
      hit: false,
      target: 1,
    });
    const leaf = decision.graph.nodes.find((node) => node.playId !== null);
    expect(leaf?.diceLeft).toEqual([]);
    expect(decision.graph.plays.map((play) => play.id)).toEqual(
      decision.graph.plays.map((_, index) => index),
    );
  });

  it("maps a decision without a graph", () => {
    expect(parsedMessage(fixtureValue("decision-turn"))).toEqual({
      type: "decision_required",
      decision: {
        turnId: 5,
        side: "black",
        kind: "turn",
        actions: ["roll", "offer_double", "offer_resign"],
        deadline: null,
      },
    });
  });

  it.each([
    { id: "ack", answer: { type: "ack", duplicate: false } },
    { id: "ack-duplicate", answer: { type: "ack", duplicate: true } },
  ])("maps the $id answer", ({ id, answer }) => {
    expect(parsedMessage(fixtureValue(id))).toEqual({
      ...answer,
      cmdId: "01a2a7ec-2200-7000-8000-000000000004",
    });
  });

  it("maps an error with and without a command id", () => {
    expect(parsedMessage(fixtureValue("error-stale-turn"))).toEqual({
      type: "error",
      cmdId: "01a2a7ec-2200-7000-8000-00000000000a",
      code: "STALE_TURN",
      message: "the command answers turn 5, but the current decision is turn 7",
    });
    expect(parsedMessage(fixtureValue("error-invalid-message"))).toMatchObject({
      type: "error",
      cmdId: null,
      code: "INVALID_MESSAGE",
    });
  });

  it("maps the presence", () => {
    expect(parsedMessage(fixtureValue("presence"))).toEqual({
      type: "presence",
      presence: { white: "offline", black: "online" },
    });
  });

  it("puts a cube that nobody owns in the middle", () => {
    const snapshot = serverFixture("snapshot-after-a-taken-double");
    const centred = replaceAt(snapshot, ["snapshot", "state", "game", "cube"], {
      value: 1,
      owner: null,
    });

    expect(parsedMessage(centred)).toMatchObject({
      snapshot: { state: { game: { cube: { value: 1, owner: "center" } } } },
    });
  });
});

describe("parseServerFrame on commentary (BG-66, BG-69)", () => {
  it("maps what a bot said with an event", () => {
    const message = parsedMessage(
      commentedEvent(
        10,
        wireLine(10),
        wireLine(10, { kind: "analysis", text: "TD: wins 51%, gammon 9%" }),
      ),
    );

    expect(message).toMatchObject({
      type: "event",
      seq: 10,
      commentary: [
        { seq: 10, author: "bot-claude-opus-5-5", side: "black", kind: "comment" },
        { seq: 10, kind: "analysis", text: "TD: wins 51%, gammon 9%" },
      ],
    });
  });

  it("maps an event that nobody commented on to no lines", () => {
    expect(parsedMessage(fixtureValue("event-play-made"))).toMatchObject({
      commentary: [],
    });
  });

  it("maps a notice as a line of its own kind", () => {
    const message = parsedMessage(commentedEvent(10, noticeLine(10)));

    expect(message).toMatchObject({ commentary: [{ kind: "notice", side: "black" }] });
  });

  it("maps the recent lines of a snapshot, oldest first", () => {
    const message = parsedMessage(commentedSnapshot(10, wireLine(6), wireLine(10)));

    expect(message).toMatchObject({
      type: "snapshot",
      commentary: [{ seq: 6 }, { seq: 10 }],
    });
  });

  it("keeps the markup of a line as the characters it is", () => {
    const text = '<img src=x onerror="alert(1)"> **bold** &amp;';

    const message = parsedMessage(commentedEvent(10, wireLine(10, { text })));

    expect(message).toMatchObject({ commentary: [{ text }] });
  });

  it("refuses a line that was said with another event, at the line's seq", () => {
    const result = parseServerFrame(JSON.stringify(commentedEvent(10, wireLine(9))));

    expect(result).toEqual({
      ok: false,
      issues: [
        {
          path: "commentary[0].seq",
          message: "a line is said with its event, 10, not 9",
        },
      ],
    });
  });

  it("refuses a snapshot's line from after the snapshot", () => {
    const result = parseServerFrame(
      JSON.stringify(commentedSnapshot(10, wireLine(6), wireLine(11))),
    );

    expect(result).toMatchObject({
      ok: false,
      issues: [{ path: "commentary[1].seq" }],
    });
  });

  it("refuses an event with no commentary field, and a line with a control character", () => {
    // JSON leaves out a key whose value is undefined: the frame has no commentary.
    const bare = { ...commentedEvent(10), commentary: undefined };

    expect(parseServerFrame(JSON.stringify(bare)).ok).toBe(false);
    expect(
      parseServerFrame(
        JSON.stringify(commentedEvent(10, wireLine(10, { text: "two\nlines" }))),
      ).ok,
    ).toBe(false);
  });

  it("reads the commentary of a watcher's event as a player's", () => {
    const result = parseWatcherFrame(JSON.stringify(commentedEvent(10, wireLine(10))));

    expect(result).toMatchObject({
      ok: true,
      message: { type: "event", commentary: [{ seq: 10 }] },
    });
  });
});

describe("parseServerFrame on frames it must refuse", () => {
  it("reports text that is not JSON", () => {
    const result = parseServerFrame("{not json");

    expect(result).toEqual({
      ok: false,
      issues: [{ path: "value", message: expect.stringMatching(/JSON/) as unknown }],
    });
  });

  it("reports an empty frame, such as a binary one", () => {
    expect(parseServerFrame("").ok).toBe(false);
  });

  it.each([
    {
      name: "an unknown message type",
      frame: replaceAt(fixtureValue("presence"), ["type"], "gossip"),
      path: "type",
    },
    {
      name: "a seq of 0",
      frame: replaceAt(fixtureValue("event-dice-rolled"), ["seq"], 0),
      path: "seq",
    },
    {
      name: "a die of 7",
      frame: replaceAt(fixtureValue("event-dice-rolled"), ["event", "dice", 1], 7),
      path: "event.dice[1]",
    },
    {
      name: "an upper-case command id",
      frame: replaceAt(
        fixtureValue("ack"),
        ["cmd_id"],
        "01A2A7EC-2200-7000-8000-000000000004",
      ),
      path: "cmd_id",
    },
  ])("reports $name at $path", ({ frame, path }) => {
    const result = parseServerFrame(JSON.stringify(frame));

    expect(result.ok).toBe(false);
    expect(result.ok ? [] : result.issues.map((issue) => issue.path)).toContain(path);
  });

  it("reports a play decision without a graph", () => {
    const frame = { ...decisionFrame("decision-play", 4), graph: null };

    expect(parseServerFrame(JSON.stringify(frame))).toEqual({
      ok: false,
      issues: [
        { path: "graph", message: "a play decision carries the graph of its roll" },
      ],
    });
  });

  it("reports a graph that cannot be walked, at the graph (BG-27)", () => {
    const frame = decisionFrame("decision-play", 4);
    const [root, ...others] = frame.graph?.nodes ?? [];
    const looping =
      root === undefined ? [] : [{ ...root, edges: [{ ...root.edges[0], target: 0 }] }];
    const broken = {
      ...frame,
      graph: { ...frame.graph, nodes: [...looping, ...others] },
    };

    expect(parseServerFrame(JSON.stringify(broken))).toEqual({
      ok: false,
      issues: [
        {
          path: "graph",
          message: "Invalid legal-move graph: node 0 has an edge to node 0.",
        },
      ],
    });
  });

  it("reports a decision of another kind that carries a graph", () => {
    const graph = decisionFrame("decision-play", 4).graph;
    const frame = { ...decisionFrame("decision-turn", 5), graph };

    expect(parseServerFrame(JSON.stringify(frame))).toEqual({
      ok: false,
      issues: [{ path: "graph", message: "a turn decision carries no graph" }],
    });
  });

  it("reports a point that both sides hold, at the board", () => {
    const snapshot = snapshotFrame(7);
    // White's point 6 is Black's point 19.
    const shared = replaceAt(
      snapshot,
      ["snapshot", "state", "game", "board", "black", 19],
      1,
    );

    const result = parseServerFrame(JSON.stringify(shared));

    expect(result).toEqual({
      ok: false,
      issues: [
        {
          path: "snapshot.state.game.board",
          message: expect.stringContaining("both sides have checkers") as unknown,
        },
      ],
    });
  });

  it("reports a cube value that is not a power of two", () => {
    const event = replaceAt(
      fixtureValue("event-cube-taken"),
      ["state", "game", "cube", "value"],
      3,
    );

    expect(parseServerFrame(JSON.stringify(event))).toEqual({
      ok: false,
      issues: [
        {
          path: "state.game.cube.value",
          message: expect.stringContaining("power of two") as unknown,
        },
      ],
    });
  });
});

describe("parseWatcherFrame", () => {
  const parse = (frame: unknown) => parseWatcherFrame(JSON.stringify(frame));

  it("maps the welcome: the two players and the side at the bottom", () => {
    expect(parse(welcomeFrame())).toEqual({
      ok: true,
      message: {
        type: "welcome",
        perspective: "white",
        seats: {
          white: {
            id: "bot-claude-opus-5-5",
            displayName: "Claude Opus 5.5",
            kind: "bot",
          },
          black: { id: "bot-td-1ply", displayName: "TD 1-ply", kind: "bot" },
        },
      },
    });
  });

  it.each(["watcher-presence", "watcher-command-refused"])(
    "reads the watcher fixture %s",
    (id) => {
      expect(parse(fixtureValue(id)).ok).toBe(true);
    },
  );

  it("maps an event and a snapshot as a player's socket does", () => {
    expect(parse(eventFrame("event-dice-rolled", 4))).toMatchObject({
      ok: true,
      message: { type: "event", seq: 4 },
    });
    expect(parse(snapshotFrame(9))).toMatchObject({
      ok: true,
      message: { type: "snapshot", snapshot: { seq: 9 } },
    });
  });

  it.each([
    { what: "a decision", frame: () => decisionFrame("decision-turn", 1) },
    {
      what: "an acknowledgement",
      frame: () => ({ type: "ack", cmd_id: "c", duplicate: false }),
    },
  ])("refuses $what, which a watcher is never sent", ({ frame }) => {
    const result = parse(frame());

    expect(result.ok).toBe(false);
  });

  it("refuses a welcome that is not about a watcher, and names the field", () => {
    const result = parse(replaceAt(welcomeFrame(), ["role"], "player"));

    expect(result).toMatchObject({ ok: false, issues: [{ path: "role" }] });
  });

  it("refuses text that is not JSON", () => {
    expect(parseWatcherFrame("{")).toMatchObject({
      ok: false,
      issues: [{ path: "value" }],
    });
  });

  it("names the field a mapper refuses (a cube that is not a power of two)", () => {
    const frame = replaceAt(snapshotFrame(9), ["snapshot", "state", "game", "cube"], {
      value: 3,
      owner: null,
    });

    expect(parse(frame)).toMatchObject({
      ok: false,
      issues: [{ path: "snapshot.state.game.cube.value" }],
    });
  });
});
