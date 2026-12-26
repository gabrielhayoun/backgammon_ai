import { expect, test } from "@playwright/test";

import { axeViolations } from "../support/axe";
import { boardAsRead, playAMatchToItsEnd } from "../support/matches";
import { openTheNewestReplay, ReplayViewer } from "../support/replay";

// A finished match, replayed (BG-46, M3's UAT-18): the replay's last event shows the
// match's final position, which is the snapshot the server keeps (BG-44's gate, here
// through the browser). The viewer shows what the server sent, so the checks compare
// what the page shows with what the room showed and the API says, and none works out a
// position (ADR-003).

/** What `GET /api/v1/matches/{id}` and the replay's frames say; only what is compared. */
interface Snapshot {
  readonly seq: number;
  readonly state: unknown;
}
interface ReplayBody {
  readonly frames: readonly { readonly seq: number; readonly state: unknown }[];
  readonly next_after: number | null;
}

test("replays a finished match event by event to its final position, which is the snapshot", async ({
  page,
}) => {
  const { room, matchId } = await playAMatchToItsEnd(page, { turns: 3 });
  const roomBoard = await boardAsRead(room.board);
  const roomScore = await room.score.textContent();

  const viewer = await openTheNewestReplay(page);

  // It starts at the first event, with the set-up on the board.
  const { count } = await viewer.place();
  await expect(viewer.announcement).toHaveText(
    `Event 1 of ${String(count)}: The match was created.`,
  );
  expect(await boardAsRead(viewer.board)).not.toBe(roomBoard);

  // It walks to the end with the Next event button, one event at a time.
  for (let frame = 2; frame <= count; frame += 1) {
    await viewer.step("Next event", frame);
  }
  await expect(viewer.announcement).toHaveText(
    new RegExp(`^Event ${String(count)} of ${String(count)}: Black wins the match\\.`),
  );
  await expect(viewer.button("Next event")).toHaveAttribute("aria-disabled", "true");

  // The board and the score are the room's, as the server's snapshot drew them.
  expect(await boardAsRead(viewer.board)).toBe(roomBoard);
  await expect(viewer.score).toHaveText(roomScore ?? "");

  // And the data under them: the snapshot is the state of the replay's last frame, and
  // the replay has one frame for each event of the match.
  const snapshot = (await (
    await page.request.get(`/api/v1/matches/${matchId}`)
  ).json()) as Snapshot;
  const replay = (await (
    await page.request.get(`/api/v1/matches/${matchId}/replay?limit=500`)
  ).json()) as ReplayBody;
  expect(replay.next_after).toBeNull();
  expect(replay.frames).toHaveLength(count);
  expect(snapshot.seq).toBe(count);
  expect(replay.frames.at(-1)?.state).toEqual(snapshot.state);
});

test("jumps to either end with the keyboard, and a link opens the same moment", async ({
  page,
}) => {
  await playAMatchToItsEnd(page, { turns: 1 });
  const viewer = await openTheNewestReplay(page);
  const { count } = await viewer.place();

  // The keys work while the focus is in the controls.
  await viewer.button("Next event").focus();
  await page.keyboard.press("End");
  await expect(viewer.announcement).toHaveText(
    new RegExp(`^Event ${String(count)} of ${String(count)}: `),
  );
  await expect(page).toHaveURL(new RegExp(`/replay\\?frame=${String(count)}$`));

  await page.keyboard.press("Home");
  await expect(viewer.announcement).toHaveText(
    /^Event 1 of \d+: The match was created\.$/,
  );

  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowRight");
  await expect(viewer.announcement).toHaveText(/^Event 3 of \d+: /);
  const moment = await viewer.announcement.textContent();
  await expect(page).toHaveURL(/\/replay\?frame=3$/);

  // The address is the moment: a page opened from it, with the same cookie, shows it.
  const reopened = await page.context().newPage();
  await reopened.goto(page.url());
  const again = new ReplayViewer(reopened);
  await again.untilShown();
  await expect(again.announcement).toHaveText(moment ?? "");
  await expect(again.scrubber).toHaveValue("3");
});

test("draws the win-probability chart of a finished match, and a click on it moves the replay", async ({
  page,
}) => {
  await playAMatchToItsEnd(page, { turns: 3 });
  const viewer = await openTheNewestReplay(page);
  const { count } = await viewer.place();

  // The server's network analysed the match (BG-64): the chart says what it plots and what
  // the numbers are, and the first event, which shows no position, has no estimate.
  await expect(
    page.getByRole("heading", { level: 2, name: "Win probability" }),
  ).toBeVisible();
  const chart = page.getByRole("img", { name: /chance to win starts at \d+%/ });
  await expect(chart).toBeVisible();
  await expect(
    page.getByText(/not a solved position, and not the match equity/),
  ).toBeVisible();
  await expect(
    page.getByText("Event 1: The network gives no estimate for this event."),
  ).toBeVisible();

  // A click at the chart's right edge is the last event, as dragging the scrubber there is.
  const box = await chart.boundingBox();
  if (box === null) {
    throw new Error("The chart has no box.");
  }
  await chart.click({ position: { x: (box.width * 392) / 400, y: box.height / 2 } });
  await expect(viewer.announcement).toHaveText(
    new RegExp(`^Event ${String(count)} of ${String(count)}: Black wins the match\\. `),
  );
  await expect(viewer.scrubber).toHaveValue(String(count));
  await expect(page).toHaveURL(new RegExp(`/replay\\?frame=${String(count)}$`));
  await expect(
    page.getByText(new RegExp(`^Event ${String(count)}: Your chance to win: \\d+%`)),
  ).toBeVisible();

  // Its data table opens from the toggle, and lists the points behind the line.
  await page.getByRole("button", { name: "Show data table" }).click();
  await expect(
    page.getByRole("table", { name: /Your chance to win by event/ }),
  ).toBeVisible();

  // The replay with its chart, the click's result and the open table have no axe violations
  // (BG-72).
  expect(await axeViolations(page)).toEqual([]);
});
