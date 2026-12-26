import { expect, type Page, test } from "@playwright/test";

import { availableBot } from "../support/bots";
import { GameRoom } from "../support/game-room";
import { FrameRecorder } from "./support";

// The README's demo (BG-79, FR-507): a guest, scripted, plays the real app, and a picture
// is taken at each step. `compose.py` makes the animated image from them, so the demo is
// code that runs again when the product changes. It needs the app that
// `scripts/readme-assets.ts` starts: the production build, seeded dice, no paid model, and
// a short pace for the arena. The bots are deterministic (the network at 0 plies has no
// time limit to hit), and the guest plays the first move the page offers, so a seed names
// one demo. See the BG-79 spec, Q001 to Q004.
//
// The six steps: the landing page; a match against TD-Gammon with a hit and a double; its
// commentary; a theme; a watched arena match between two bots; a replay with its chart.

/** The most turns the guest plays while it waits for a hit. */
const MOST_TURNS_FOR_A_HIT = 8;

/** The arena match's events at which the pictures of the watched match are taken. */
const WATCHED_AT = [4, 14, 26] as const;

/** The bots' ids in the catalogue: the demo's opponent, and the two of the arena. */
const OPPONENT = "bot-td-0ply";
const WHITE_OF_ARENA = "bot-td-0ply";
const BLACK_OF_ARENA = "bot-pubeval";

/** The moves tab's events, as text. */
async function eventsOf(room: GameRoom): Promise<readonly string[]> {
  return room.moves.allTextContents();
}

/** Waits until a list of events has this many, and has stopped growing for a moment. */
async function untilEvents(page: Page, count: number): Promise<void> {
  const events = page.getByRole("tabpanel", { name: "Moves" }).getByRole("listitem");
  await expect
    .poll(() => events.count(), { timeout: 60_000 })
    .toBeGreaterThanOrEqual(count);
}

test("the README's demo plays through the six steps", async ({ page }) => {
  const frames = new FrameRecorder(page);
  await frames.start();

  // 1. The landing page: its hero replays a recorded match, paused for a visitor who asks
  // for reduced motion; the clock is the test's, so that each press moves it the same way.
  await page.clock.install({ time: new Date("2026-12-26T10:00:00Z") });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Backgammon, against AIs that learned to play",
  );
  await expect(page.getByRole("button", { name: "Play the replay" })).toBeVisible();
  await page.clock.pauseAt(new Date("2026-12-26T10:00:30Z"));
  await frames.shot({
    step: 1,
    caption: "A landing page whose board replays a real bot match",
    ms: 1600,
    settled: false,
  });
  await page.getByRole("button", { name: "Play the replay" }).click();
  await page.clock.runFor(20_000);
  await frames.shot({
    step: 1,
    caption: "A landing page whose board replays a real bot match",
    ms: 1600,
    settled: false,
  });
  await page.clock.resume();

  // 2. The bot picker: the ladder, each rung with its measured rating.
  const opponent = await availableBot(page, OPPONENT);
  await page.goto("/play");
  const row = page.getByRole("radio", { name: opponent.display_name, exact: true });
  await row.check();
  await frames.shot({
    step: 2,
    caption: "Pick a bot from the ladder, each with its measured rating",
    ms: 2000,
    from: row,
    above: 340,
  });

  // 2b. A match against it: a hit, then a double.
  await page.getByRole("button", { name: "Start the game" }).click();
  const room = new GameRoom(page);
  await expect(room.title).toBeVisible();
  await room.untilPlayable();
  await frames.shot({
    step: 2,
    caption: "A 5-point match against TD-Gammon: the server knows every rule",
    ms: 1600,
    from: room.title,
    above: 14,
  });
  // The guest plays on until the bot's reply hits it: its checker waits on the bar.
  let hit = false;
  for (let turn = 0; turn < MOST_TURNS_FOR_A_HIT && !hit; turn += 1) {
    await room.playATurn();
    await room.untilRollIsOffered();
    const last = (await eventsOf(room)).at(-1) ?? "";
    hit = last.startsWith("Black played") && last.includes("*");
  }
  expect(hit, "a seed whose bot hits the guest in its first turns").toBe(true);
  const double = page.getByRole("button", { name: "Double", exact: true });
  await expect(double).toBeVisible();
  await frames.shot({
    step: 2,
    caption: "A hit: your checker is on the bar, and you may double before you roll",
    ms: 2000,
    from: room.decision,
    above: 500,
  });
  await double.click();
  await expect(
    room.moves.filter({ hasText: /^Black takes the double\.$/ }),
  ).toHaveCount(1);
  await expect(room.somethingToDo.first()).toBeVisible();
  await frames.shot({
    step: 2,
    caption: "TD-Gammon takes the double: the cube is at 2, and it owns it",
    ms: 2000,
    from: room.board,
    above: 56,
  });
  await room.playATurn();
  await room.untilRollIsOffered();

  // 3. The commentary: what the network thinks of each of its plays.
  const tab = page.getByRole("tab", { name: "Commentary" });
  await tab.click();
  await expect(
    page.getByRole("list", { name: "Commentary" }).getByRole("listitem").first(),
  ).toContainText(/wins \d+%, gammon \d+%/);
  await frames.shot({
    step: 3,
    caption: "The Commentary tab: the network's win and gammon chances for each play",
    ms: 2200,
    from: tab,
    above: 330,
  });

  // 4. A theme: six presets, and the whole app changes at once.
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Settings" })
    .click();
  const themes = page.getByRole("heading", { name: "Theme", exact: true });
  await expect(themes).toBeVisible();
  await frames.shot({
    step: 4,
    caption: "Settings: six themes, colour-blind-safe and high-contrast ones included",
    ms: 1600,
    from: themes,
    above: 80,
  });
  await page.getByRole("radio", { name: /^Midnight/ }).check();
  await expect(page.getByRole("radio", { name: /^Midnight/ })).toBeChecked();
  await frames.shot({
    step: 4,
    caption: "Choose Midnight: the board, the pages and the chart follow at once",
    ms: 1800,
    from: themes,
    above: 80,
  });

  // 5. The arena: two bots, watched live.
  const white = await availableBot(page, WHITE_OF_ARENA);
  const black = await availableBot(page, BLACK_OF_ARENA);
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Arena" })
    .click();
  await page
    .getByRole("group", { name: "White" })
    .getByRole("radio", { name: white.display_name, exact: true })
    .check();
  const blackRow = page
    .getByRole("group", { name: "Black" })
    .getByRole("radio", { name: black.display_name, exact: true });
  await blackRow.check();
  await page.getByRole("spinbutton", { name: "Points to win" }).fill("1");
  await frames.shot({
    step: 5,
    caption: "The arena: pick any two bots and watch them play each other",
    ms: 1800,
    from: blackRow,
    above: 40,
  });
  await page.getByRole("button", { name: "Start the match" }).click();
  await expect(page).toHaveURL(/\/arena\/[^/]+$/);
  const title = page.getByRole("heading", { level: 1 });
  await expect(title).toContainText(`${white.display_name} (White) against`);
  await untilEvents(page, WATCHED_AT[0]);
  await frames.shot({
    step: 5,
    caption: "Live, move by move: you can only watch, the bots decide",
    ms: 1600,
    from: title,
    above: 40,
    still: false,
    settled: false,
  });
  for (const count of WATCHED_AT.slice(1)) {
    await untilEvents(page, count);
    await frames.shot({
      step: 5,
      caption: "Live, move by move: you can only watch, the bots decide",
      ms: 1300,
      from: page.getByRole("group", { name: "Backgammon board" }),
      above: 50,
      still: false,
      settled: false,
    });
  }

  // 6. The replay of the guest's match, with the network's win probability.
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "History" })
    .click();
  await page
    .getByRole("link", { name: /^Replay the / })
    .first()
    .click();
  await expect(
    page.getByRole("heading", { level: 1, name: /^Replay: / }),
  ).toBeVisible();
  await page.getByRole("button", { name: "End", exact: true }).click();
  const chart = page.getByRole("heading", { name: "Win probability" });
  await expect(chart).toBeVisible();
  await frames.shot({
    step: 6,
    caption: "Replay any match you played, with the network's view of each play",
    ms: 2200,
    from: page.getByRole("group", { name: "Replay board" }),
    above: 50,
  });
  await frames.shot({
    step: 6,
    caption: "The win-probability chart: the cube, the swings, and where you are",
    ms: 2600,
    from: chart,
    above: 30,
  });
  await frames.finish();
});
