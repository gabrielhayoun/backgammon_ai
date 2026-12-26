import type { Page } from "@playwright/test";

import { PROTOCOL_VERSION } from "../../src/shared/api/protocol-version";
import { randomCommandId } from "../../src/shared/ws/command-id";

// A command sent by hand over a watcher's socket (BG-72). The watch view has nothing to
// press, so the browser itself never sends a command from it; the spec is the one who
// does, as a hostile script on the page would, over a socket the page opens with its own
// cookie and Origin. The server must refuse each command: a watcher holds no seat.

/** What the server answered to a command: the fields of its `error` frame. */
export interface Refusal {
  readonly type: string;
  readonly code: string;
  readonly cmd_id: string;
}

/**
 * Opens the match's socket from a page, says `hello`, sends commands once the server has
 * welcomed the page, and returns the server's answer to each.
 *
 * @param page - A page of a guest that watches an exhibition (or any guest).
 * @param matchId - The match's id.
 * @param types - The commands to send, such as `roll` or `offer_resign`.
 * @returns The answers, in the order of the commands.
 */
export async function sendCommandsByHand(
  page: Page,
  matchId: string,
  types: readonly string[],
): Promise<readonly Refusal[]> {
  // The commands are valid in form, as a client sends them: a UUIDv7 id, the decision's id
  // and, for a play, a play id; the server refuses them for who sends them, not for how
  // they are written.
  const commands = types.map((type) => ({
    type,
    cmd_id: randomCommandId(),
    turn_id: 1,
    ...(type === "submit_play" ? { play_id: 1 } : {}),
    ...(type === "offer_resign" ? { level: "single" } : {}),
  }));
  return page.evaluate(
    ({ id, hello, sent }) =>
      new Promise<readonly Refusal[]>((resolve, reject) => {
        const socket = new WebSocket(
          `${location.origin.replace(/^http/, "ws")}/ws/matches/${id}`,
        );
        const answers: Refusal[] = [];
        const timer = setTimeout(() => {
          socket.close();
          reject(
            new Error(`No answer to every command: got ${String(answers.length)}.`),
          );
        }, 15_000);
        socket.onopen = () => {
          socket.send(JSON.stringify(hello));
        };
        socket.onerror = () => {
          reject(new Error("The match socket failed."));
        };
        socket.onmessage = (event: MessageEvent<string>) => {
          const message = JSON.parse(event.data) as Refusal & { type: string };
          if (message.type === "welcome") {
            for (const command of sent) {
              socket.send(JSON.stringify(command));
            }
          } else if (message.type === "error") {
            answers.push(message);
            if (answers.length === sent.length) {
              clearTimeout(timer);
              socket.close();
              resolve(answers);
            }
          }
        };
      }),
    {
      id: matchId,
      hello: { type: "hello", protocol_version: PROTOCOL_VERSION, last_seq: 0 },
      sent: commands,
    },
  );
}
