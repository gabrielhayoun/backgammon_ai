import { expect, test } from "@playwright/test";

import { type GameRoom, startGame } from "../support/game-room";
import { MatchSocketRelay } from "../support/match-socket";

// A duplicated command (BG-30, ADR-005): the server applies a command once however often
// it arrives with the same `cmd_id`, and answers the second arrival with `ack` and
// `duplicate: true`. The relay (support/match-socket.ts) makes the page's own frame arrive
// twice, two ways (spec Q005): by losing the answer, so the page sends the command again
// after reconnecting, as it does for real; and by sending the frame twice in a row. Both
// roll the dice, which needs no knowledge of the position, and which the server draws: a
// roll applied twice would show as a second `dice_rolled` event for one command.

test("a command whose answer was lost is sent again, acknowledged as a duplicate and applied once", async ({
  page,
}) => {
  const relay = await MatchSocketRelay.attach(page);
  const room = await startGame(page);
  await room.untilRollIsOffered();
  const passesBefore = await room.passes.count();

  relay.loseTheAckOfTheNext("roll");
  await room.roll.click();

  // The page sends the roll again once it is connected, with the same id.
  await expect.poll(() => relay.framesOf("page", "roll").length).toBe(2);
  const [first, second] = relay.framesOf("page", "roll");
  expect(second?.message.cmd_id).toBe(first?.message.cmd_id);
  expect(second?.connection).toBeGreaterThan(first?.connection ?? Infinity);
  await expectAcknowledgedOnceThenAsDuplicate(relay, first?.message.cmd_id);

  await expectEachRollAppliedOnce(relay, room);
  await finishTheTurn(room, passesBefore);
  await expectEachRollAppliedOnce(relay, room);
});

test("a frame sent twice on one connection is acknowledged as a duplicate and applied once", async ({
  page,
}) => {
  const relay = await MatchSocketRelay.attach(page);
  const room = await startGame(page);
  await room.untilRollIsOffered();
  const passesBefore = await room.passes.count();

  relay.sendTheNextTwice("roll");
  await room.roll.click();

  await expect.poll(() => relay.framesOf("page", "roll").length).toBe(2);
  const [first, second] = relay.framesOf("page", "roll");
  expect(second?.message.cmd_id).toBe(first?.message.cmd_id);
  expect(second?.connection).toBe(first?.connection);
  await expectAcknowledgedOnceThenAsDuplicate(relay, first?.message.cmd_id);

  await expectEachRollAppliedOnce(relay, room);
  await finishTheTurn(room, passesBefore);
  await expectEachRollAppliedOnce(relay, room);
});

async function expectAcknowledgedOnceThenAsDuplicate(
  relay: MatchSocketRelay,
  cmdId: unknown,
): Promise<void> {
  await expect
    .poll(() => relay.answersTo(cmdId).map(({ message }) => message))
    .toMatchObject([
      { type: "ack", duplicate: false },
      { type: "ack", duplicate: true },
    ]);
}

/**
 * Checks that the guest's rolls in the match's log are as many as the rolls it asked for
 * (one per `cmd_id`), and as many as the moves tab lists.
 */
async function expectEachRollAppliedOnce(
  relay: MatchSocketRelay,
  room: GameRoom,
): Promise<void> {
  const asked = new Set(relay.framesOf("page", "roll").map((f) => f.message.cmd_id));
  const applied = relay
    .eventsOf("dice_rolled")
    .filter(({ fields }) => fields.side === "white");
  expect(applied).toHaveLength(asked.size);
  await expect(room.moves.filter({ hasText: /^White rolled / })).toHaveCount(
    asked.size,
  );
}

/** Plays what the roll led to (a roll that allows no move passes the turn), then waits for the bot's reply. */
async function finishTheTurn(room: GameRoom, passesBefore: number): Promise<void> {
  await room.playWhatWasRolled(passesBefore);
  await room.untilRollIsOffered();
}
