import { writeFile } from "node:fs/promises";

import { expect, test } from "@playwright/test";

import { GameRoom, startGame } from "../support/game-room";
import { playAMatchToItsEnd } from "../support/matches";

// What `make lighthouse` needs on the server before it measures (BG-77): one guest, who
// plays the way a person does, and what the main pages show of it: a finished match (the
// history, and the replay with its chart), a match in progress (the game room), and an
// exhibition between two free bots that stays live (the arena's list and the watch
// page). The spec writes the guest's cookie and the addresses to `LH_SEED_FILE` for
// `scripts/lighthouse.ts`, which then runs Lighthouse as that guest. It runs only there:
// `playwright.lighthouse.config.ts` is the one config that finds it.

const SEED_FILE = process.env.LH_SEED_FILE;
const SESSION_COOKIE = "bg_session";

test("the guest of the Lighthouse run has its pages", async ({ page, context }) => {
  test.skip(SEED_FILE === undefined, "LH_SEED_FILE names where the seed is written");

  const finished = await playAMatchToItsEnd(page, { turns: 1 });
  const room = await startGame(page, { points: 5 });
  await room.untilPlayable();
  await new GameRoom(page).playATurn();
  const roomId = new URL(page.url()).pathname.split("/")[2];

  // From the page, so that the request carries the page's Origin, as a person's does. The
  // match is long and slow (the server's arena pace), so it outlasts the whole run.
  const watchId = await page.evaluate(async () => {
    const response = await fetch("/api/v1/arena/matches", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        white: "bot-td-0ply",
        black: "bot-random",
        format: { type: "match", length: 64 },
        white_difficulty: null,
        black_difficulty: null,
      }),
    });
    const body = (await response.json()) as { readonly match_id?: string };
    return response.ok ? (body.match_id ?? "") : `HTTP ${String(response.status)}`;
  });
  expect(watchId).toMatch(/^[0-9a-f-]{36}$/);

  const cookie = (await context.cookies()).find((item) => item.name === SESSION_COOKIE);
  expect(cookie).toBeDefined();
  await writeFile(
    SEED_FILE ?? "",
    JSON.stringify({
      cookie: `${SESSION_COOKIE}=${cookie?.value ?? ""}`,
      roomId,
      replayId: finished.matchId,
      watchId,
    }),
  );
});
