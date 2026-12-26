import { type BrowserContext, expect, type Page, test } from "@playwright/test";

import {
  colorSchemeOf,
  getThemePreset,
  THEME_PRESETS,
  type ThemePresetId,
} from "../../src/domain/theme";
import { axeViolations } from "../support/axe";
import { GameRoom, startGame } from "../support/game-room";
import { playAMatchToItsEnd } from "../support/matches";
import { historyRows } from "../support/replay";
import {
  clippedTextProblems,
  focusProblems,
  motionProblems,
  overflowProblems,
  structureProblems,
  TEXT_SPACING_CSS,
} from "../support/sweep";
import { SETTINGS_PATH } from "../support/theme-editor";

// The accessibility sweep (BG-77, FR-412): every page of the app, in each of the six
// presets (which are light or dark themselves, ADR-008), with the same axe rules as the
// other scans (WCAG 2.0 to 2.2 A and AA, best practices and target size, none disabled),
// and the checks that axe cannot make: a visible focus indicator on what Tab reaches,
// headings and landmarks in order, no sideways scroll at 200% zoom, no text cut off with
// the spacing of WCAG 1.4.12, and nothing moving under reduced motion. The pages are the
// ones the platform's guest sees, seeded as `make lighthouse` seeds them: a finished
// match, a match in progress and an exhibition between two free bots that is still being
// played. Colours do not change between engines, so the sweep runs in Chromium only; it
// is the sweep the owner runs natively (`npm run e2e:stack -- accessibility-sweep`).

test.describe.configure({ mode: "serial" });
test.skip(
  ({ browserName }) => browserName !== "chromium",
  "the sweep's colours and structure do not depend on the engine; Chromium runs it",
);

/** The pages the guest's seeding made. */
interface Seeded {
  readonly cookies: Parameters<BrowserContext["addCookies"]>[0];
  readonly roomId: string;
  readonly replayId: string;
  readonly watchId: string;
}

let seeded: Seeded | undefined;

/** A page of the app, and what shows that it has finished drawing. */
interface SweepPage {
  readonly name: string;
  readonly path: (seeded: Seeded) => string;
  readonly ready: (page: Page) => Promise<void>;
}

const heading = (page: Page, name: string | RegExp) =>
  expect(page.getByRole("heading", { level: 1, name })).toBeVisible();

const PAGES: readonly SweepPage[] = [
  {
    name: "landing",
    path: () => "/",
    ready: async (page) => {
      await heading(page, "Backgammon, against AIs that learned to play");
      await expect(
        page.getByRole("figure", { name: /A recorded game of backgammon between/ }),
      ).toBeVisible();
    },
  },
  {
    name: "play",
    path: () => "/play",
    ready: async (page) => {
      await expect(page.getByRole("button", { name: "Start the game" })).toBeEnabled();
    },
  },
  {
    name: "game room",
    path: (s) => `/matches/${s.roomId}`,
    ready: async (page) => {
      await new GameRoom(page).untilPlayable();
    },
  },
  {
    name: "history",
    path: () => "/history",
    ready: async (page) => {
      await expect(historyRows(page).first()).toBeVisible();
    },
  },
  {
    name: "replay",
    path: (s) => `/matches/${s.replayId}/replay`,
    ready: async (page) => {
      await heading(page, /^Replay: /);
      await expect(page.getByRole("group", { name: "Replay board" })).toBeVisible();
      await expect(
        page.getByRole("heading", { level: 2, name: "Win probability" }),
      ).toBeVisible();
      await expect(
        page.getByRole("img", { name: /chance to win starts at/ }),
      ).toBeVisible();
    },
  },
  {
    name: "arena",
    path: () => "/arena",
    ready: async (page) => {
      await heading(page, "The arena");
      await expect(page.getByRole("button", { name: "Start the match" })).toBeEnabled();
      await expect(page.getByRole("list", { name: "Playing now" })).toBeVisible();
    },
  },
  {
    name: "watch",
    path: (s) => `/arena/${s.watchId}`,
    ready: async (page) => {
      await expect(page.getByText("You are watching this match")).toBeVisible();
      await expect(page.getByRole("status", { name: "Connection" })).toContainText(
        "Connected",
      );
    },
  },
  {
    name: "leaderboard",
    path: () => "/leaderboard",
    ready: async (page) => {
      await heading(page, "Leaderboard");
      await expect(page.getByRole("table")).toBeVisible();
    },
  },
  {
    name: "settings",
    path: () => SETTINGS_PATH,
    ready: async (page) => {
      await heading(page, "Settings");
      await expect(
        page.getByRole("group", { name: "Choose a theme" }).getByRole("radio"),
      ).toHaveCount(THEME_PRESETS.length + 1);
    },
  },
  {
    name: "theme editor",
    path: () => "/settings/theme",
    ready: async (page) => {
      await heading(page, "Theme editor");
      await expect(page.getByRole("figure")).toBeVisible();
    },
  },
  {
    name: "not found",
    path: () => "/no/such/page",
    ready: async (page) => {
      await heading(page, "Page not found");
    },
  },
];

function theSeeding(): Seeded {
  if (seeded === undefined) {
    throw new Error("The seeding test did not run.");
  }
  return seeded;
}

/** Opens a page in the theme a preset names, as a guest who chose it in the settings. */
async function open(page: Page, sweep: SweepPage): Promise<void> {
  await page.goto(sweep.path(theSeeding()));
  await sweep.ready(page);
  // Fonts and images settle before anything is measured.
  await page.evaluate(async () => {
    await document.fonts.ready;
  });
}

test("the guest has a finished match, a match in progress and an exhibition to scan", async ({
  page,
  context,
}) => {
  const finished = await playAMatchToItsEnd(page, { turns: 1 });
  const room = await startGame(page, { points: 5 });
  await room.untilPlayable();
  await room.playATurn();
  const roomId = new URL(page.url()).pathname.split("/")[2] ?? "";

  // From the page, so that the request carries its Origin as a person's does. The match is
  // long, and the server's arena pace slow, so it outlasts the sweep.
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
  expect(watchId, "the arena started an exhibition").toMatch(/^[0-9a-f-]{36}$/);
  seeded = {
    cookies: await context.cookies(),
    roomId,
    replayId: finished.matchId,
    watchId,
  };
});

function chooseTheme(presetId: ThemePresetId): string {
  // This replaces the stored preferences on every page, so the sound stays off here too.
  return JSON.stringify({
    version: 1,
    sound: false,
    theme: { kind: "preset", id: presetId },
  });
}

for (const preset of THEME_PRESETS) {
  const scheme = colorSchemeOf(getThemePreset(preset.id).theme);
  test(`every page has no axe violation in ${preset.theme.name} (${scheme})`, async ({
    page,
    context,
  }) => {
    test.setTimeout(240_000);
    await context.addCookies(theSeeding().cookies);
    await context.addInitScript((stored) => {
      localStorage.setItem("bg.preferences.v1", stored);
    }, chooseTheme(preset.id));

    const failures: string[] = [];
    for (const sweep of PAGES) {
      await open(page, sweep);
      if (sweep.name === "settings") {
        // The preset is the one the page wears, not the default (the scan means nothing else).
        await expect(
          page
            .getByRole("group", { name: "Choose a theme" })
            .getByRole("radio", { name: new RegExp(`^${preset.theme.name}`) }),
        ).toBeChecked();
      }
      for (const violation of await axeViolations(page)) {
        failures.push(`${sweep.name}: ${violation}`);
      }
    }
    expect(failures).toEqual([]);
  });
}

test.describe("the checks axe cannot make, on every page", () => {
  test.beforeEach(async ({ context }) => {
    await context.addCookies(theSeeding().cookies);
  });

  test("headings and landmarks are in order", async ({ page }) => {
    test.setTimeout(120_000);
    const failures: string[] = [];
    for (const sweep of PAGES) {
      await open(page, sweep);
      for (const problem of await structureProblems(page)) {
        failures.push(`${sweep.name}: ${problem}`);
      }
    }
    expect(failures).toEqual([]);
  });

  test("what Tab reaches shows where the focus is", async ({ page }) => {
    test.setTimeout(180_000);
    const failures: string[] = [];
    for (const sweep of PAGES) {
      await open(page, sweep);
      for (const problem of await focusProblems(page)) {
        failures.push(`${sweep.name}: ${problem}`);
      }
    }
    expect(failures).toEqual([]);
  });

  test("nothing scrolls sideways at 200% zoom, and no text is cut off with increased spacing", async ({
    page,
  }) => {
    test.setTimeout(180_000);
    const failures: string[] = [];
    for (const sweep of PAGES) {
      // 640 CSS pixels wide is a 1280 pixel window at 200% zoom (WCAG 1.4.4).
      await page.setViewportSize({ width: 640, height: 360 });
      await open(page, sweep);
      for (const problem of await overflowProblems(page)) {
        failures.push(`${sweep.name} at 200%: ${problem}`);
      }
      // The spacing of WCAG 1.4.12, on the phone's width (FR-401), where text wraps most.
      await page.setViewportSize({ width: 390, height: 844 });
      await page.addStyleTag({ content: TEXT_SPACING_CSS });
      for (const problem of [
        ...(await clippedTextProblems(page)),
        ...(await overflowProblems(page)),
      ]) {
        failures.push(`${sweep.name} with increased spacing: ${problem}`);
      }
    }
    expect(failures).toEqual([]);
  });

  test("nothing moves when the guest asks for reduced motion", async ({ page }) => {
    test.setTimeout(120_000);
    const failures: string[] = [];
    for (const sweep of PAGES) {
      await open(page, sweep);
      // Let a pending transition or the live match's last move begin, if it is going to.
      await page.waitForTimeout(500);
      for (const problem of await motionProblems(page)) {
        failures.push(`${sweep.name}: ${problem}`);
      }
    }
    expect(failures).toEqual([]);
  });
});
