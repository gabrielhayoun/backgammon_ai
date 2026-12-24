import { expect, it } from "vitest";

import { commandIdSequence } from "../../test/command-ids";
import { FakeSocketServer } from "../../test/fake-socket";
import { ManualScheduler } from "../../test/manual-scheduler";
import {
  ackFrame,
  decisionFrame,
  errorFrame,
  eventFrame,
  newMatchSnapshot,
  presenceFrame,
} from "../../test/protocol-frames";
import { toMatchSnapshot } from "../match";
import { WsClient } from "../ws";
import { GameSession } from "./game-session";
import { GameSessions } from "./game-sessions";

const ID = (n: number) => `01a2a7ec-220${String(n)}-7000-8000-000000000000`;

async function settle(): Promise<void> {
  await Promise.resolve();
  await Promise.resolve();
}

/**
 * I002: a scripted match against Random through a real `WsClient`, from the REST
 * snapshot that opens the room to a reconnect with a resent command and a stale turn.
 */
it("plays a scripted match: hello, decisions, commands, a reconnect and a stale turn", async () => {
  const server = new FakeSocketServer();
  const scheduler = new ManualScheduler();
  const sessions = new GameSessions(
    (matchId) =>
      new GameSession({
        matchId,
        client: (lastSeq) =>
          new WsClient({
            url: `ws://localhost:3000/ws/matches/${matchId}`,
            socketFactory: server.factory,
            scheduler,
            lastSeq,
            renewSession: () => Promise.resolve(),
            random: () => 0,
            createCommandId: commandIdSequence(),
          }),
      }),
  );
  const session = sessions.open(toMatchSnapshot(newMatchSnapshot(1)));
  session.connect(new AbortController().signal);

  // The first connection: hello with the REST snapshot's seq; the bot's game starts.
  const first = server.accept();
  first.deliver(presenceFrame("online", "online"));
  first.deliver(eventFrame("event-game-started", 2));
  first.deliver(eventFrame("event-opening-rolled", 3));
  first.deliver(decisionFrame("decision-play", 3, "white"));
  expect(first.sent).toEqual([{ type: "hello", protocol_version: 2, last_seq: 1 }]);
  expect(session.store.getState()).toMatchObject({
    seq: 3,
    match: { phase: "awaiting_play" },
    decision: { kind: "play", turnId: 3 },
    presence: { white: "online", black: "online" },
  });

  // White plays; the bot answers; the next decision comes before the play's ack.
  const { decision } = session.store.getState();
  const play = decision?.kind === "play" ? decision.graph.plays[1] : undefined;
  if (play === undefined) {
    throw new Error("Expected a play decision with several plays.");
  }
  session.act({ type: "submit_play", playId: play.id });
  first.deliver(eventFrame("event-play-made", 4));
  first.deliver(eventFrame("event-dice-rolled", 5));
  first.deliver(eventFrame("event-play-made", 6));
  first.deliver(decisionFrame("decision-turn", 6, "white"));
  first.deliver(ackFrame(ID(0)));
  await settle();
  expect(first.sentOfType("submit_play")).toEqual([
    { type: "submit_play", cmd_id: ID(0), turn_id: 3, play_id: play.id },
  ]);
  expect(session.store.getState()).toMatchObject({
    seq: 6,
    answering: null,
    decision: { kind: "turn", turnId: 6 },
    lastEvent: { seq: 6, event: { type: "play_made" } },
  });

  // White rolls; the server stops before it answers (1012), and the client reconnects.
  session.act({ type: "roll" });
  first.drop(1012);
  expect(session.connection.getState().status).toMatchObject({ kind: "waiting" });
  scheduler.runNext();
  const second = server.accept();
  expect(second.sent).toEqual([
    { type: "hello", protocol_version: 2, last_seq: 6 },
    { type: "roll", cmd_id: ID(1), turn_id: 6 },
  ]);
  expect(session.store.getState().decision).toBeNull();

  // The server had applied the roll: the catch-up replays it, and the resend is a duplicate.
  second.deliver(eventFrame("event-dice-rolled", 7));
  second.deliver(presenceFrame("online", "online"));
  second.deliver(decisionFrame("decision-play", 7, "white"));
  second.deliver(ackFrame(ID(1), true));
  await settle();
  expect(session.store.getState()).toMatchObject({
    seq: 7,
    answering: null,
    decision: { kind: "play", turnId: 7 },
  });

  // A play that arrives too late is refused: the player is told, and the client resyncs.
  session.act({ type: "submit_play", playId: play.id });
  second.deliver(errorFrame(ID(2), "STALE_TURN", "the turn has moved on"));
  await settle();
  expect(session.store.getState().notice).toMatchObject({
    kind: "refusal",
    code: "STALE_TURN",
  });
  expect(second.sentOfType("hello").map((hello) => hello.last_seq)).toEqual([6, 7]);
});
