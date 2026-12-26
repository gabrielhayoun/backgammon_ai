import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { getThemePreset, parseThemeOrThrow } from "../../domain/theme";
import { buildThemeInput } from "../../test/builders/theme";
import { setPrefersReducedMotion } from "../../test/match-media";
import { MemoryStorage } from "../../test/memory-storage";
import { DEFAULT_NEW_GAME, parseNewGame } from "./new-game";
import {
  DEFAULT_PREFERENCES,
  Preferences,
  PREFERENCES_STORAGE_KEY,
  speedFactor,
} from "./preferences";
import { prefersReducedMotion, usePrefersReducedMotion } from "./reduced-motion";
import { usePreferences } from "./use-preferences";

const CUSTOM_THEME = parseThemeOrThrow(buildThemeInput(), "the test theme");

function stored(value: unknown): MemoryStorage {
  const storage = new MemoryStorage();
  storage.items.set(PREFERENCES_STORAGE_KEY, JSON.stringify(value));
  return storage;
}

function storedJson(storage: MemoryStorage): unknown {
  return JSON.parse(storage.items.get(PREFERENCES_STORAGE_KEY) ?? "null");
}

describe("Preferences when nothing is stored", () => {
  it("follows the system, at Normal speed with sound, with no storage at all", () => {
    expect(new Preferences(null).store.getState()).toEqual({
      theme: { kind: "system" },
      customTheme: null,
      speed: "normal",
      sound: true,
      announceCommentary: true,
      newGame: DEFAULT_NEW_GAME,
    });
    expect(DEFAULT_PREFERENCES).toEqual(new Preferences(null).store.getState());
  });

  it("starts from the defaults for an empty storage", () => {
    expect(new Preferences(new MemoryStorage()).store.getState()).toEqual(
      DEFAULT_PREFERENCES,
    );
  });
});

describe("Preferences reading what is stored", () => {
  it("reads a stored preset, speed and sound", () => {
    const storage = stored({
      version: 1,
      theme: { kind: "preset", id: "midnight" },
      customTheme: null,
      speed: "fast",
      sound: false,
    });

    expect(new Preferences(storage).store.getState()).toEqual({
      theme: { kind: "preset", id: "midnight" },
      customTheme: null,
      speed: "fast",
      sound: false,
      announceCommentary: true,
      newGame: DEFAULT_NEW_GAME,
    });
  });

  it("reads a stored custom theme, parsed and read-only", () => {
    const storage = stored({
      version: 1,
      theme: { kind: "custom" },
      customTheme: buildThemeInput(),
      speed: "normal",
      sound: true,
    });

    const state = new Preferences(storage).store.getState();

    expect(state.theme).toEqual({ kind: "custom" });
    expect(state.customTheme).toEqual(CUSTOM_THEME);
    expect(Object.isFrozen(state.customTheme)).toBe(true);
  });

  it("keeps a saved theme that is not the chosen one", () => {
    const storage = stored({
      version: 1,
      theme: { kind: "preset", id: "high-contrast" },
      customTheme: buildThemeInput(),
      speed: "normal",
      sound: true,
    });

    const state = new Preferences(storage).store.getState();

    expect(state.theme).toEqual({ kind: "preset", id: "high-contrast" });
    expect(state.customTheme).toEqual(CUSTOM_THEME);
  });

  it("drops a stored theme that no longer parses, and keeps the speed and sound", () => {
    const storage = stored({
      version: 1,
      theme: { kind: "custom" },
      customTheme: { ...buildThemeInput(), ui: { surface: "#ffffff" } },
      speed: "slow",
      sound: false,
    });

    expect(new Preferences(storage).store.getState()).toEqual({
      theme: { kind: "system" },
      customTheme: null,
      speed: "slow",
      sound: false,
      announceCommentary: true,
      newGame: DEFAULT_NEW_GAME,
    });
  });

  it("follows the system when the choice is custom and no theme is saved", () => {
    const storage = stored({
      version: 1,
      theme: { kind: "custom" },
      customTheme: null,
      speed: "normal",
      sound: true,
    });

    expect(new Preferences(storage).store.getState().theme).toEqual({
      kind: "system",
    });
  });

  it("follows the system when the stored preset no longer exists", () => {
    const storage = stored({
      version: 1,
      theme: { kind: "preset", id: "gone" },
      customTheme: null,
      speed: "fast",
      sound: true,
    });

    const state = new Preferences(storage).store.getState();

    expect(state.theme).toEqual({ kind: "system" });
    expect(state.speed).toBe("fast");
  });

  it.each([
    [
      "an unknown speed",
      { speed: "warp", sound: false },
      { speed: "normal", sound: false },
    ],
    [
      "a sound that is not a boolean",
      { speed: "fast", sound: "yes" },
      { speed: "fast", sound: true },
    ],
    ["missing speed and sound", {}, { speed: "normal", sound: true }],
  ])("falls back field by field on %s", (_name, fields, expected) => {
    const storage = stored({
      version: 1,
      theme: { kind: "preset", id: "midnight" },
      customTheme: null,
      ...fields,
    });

    expect(new Preferences(storage).store.getState()).toEqual({
      theme: { kind: "preset", id: "midnight" },
      customTheme: null,
      announceCommentary: true,
      newGame: DEFAULT_NEW_GAME,
      ...expected,
    });
  });

  it.each([
    ["text that is not JSON", "{fast"],
    ["JSON that is not an object", "[1, 2]"],
    ["another version", JSON.stringify({ version: 2, speed: "fast" })],
    ["the old feel format", JSON.stringify({ speed: "fast", sound: false })],
    ["null", "null"],
  ])("falls back to the defaults on %s", (_name, text) => {
    const storage = new MemoryStorage();
    storage.items.set(PREFERENCES_STORAGE_KEY, text);

    expect(new Preferences(storage).store.getState()).toEqual(DEFAULT_PREFERENCES);
  });

  it("falls back to the defaults when the storage refuses to be read", () => {
    const storage = new MemoryStorage();
    storage.failingReads = true;

    expect(new Preferences(storage).store.getState()).toEqual(DEFAULT_PREFERENCES);
  });
});

describe("Preferences changing", () => {
  it("keeps each change in storage, and reads it back", () => {
    const storage = new MemoryStorage();
    const preferences = new Preferences(storage);

    preferences.setTheme({ kind: "preset", id: "nordic-minimal" });
    preferences.setSpeed("fast");
    preferences.setSound(false);

    expect(preferences.store.getState()).toEqual({
      theme: { kind: "preset", id: "nordic-minimal" },
      customTheme: null,
      speed: "fast",
      sound: false,
      announceCommentary: true,
      newGame: DEFAULT_NEW_GAME,
    });
    expect(storedJson(storage)).toEqual({
      version: 1,
      theme: { kind: "preset", id: "nordic-minimal" },
      customTheme: null,
      speed: "fast",
      sound: false,
      announceCommentary: true,
      newGame: DEFAULT_NEW_GAME,
    });
    expect(new Preferences(storage).store.getState()).toEqual(
      preferences.store.getState(),
    );
  });

  it("saves a custom theme and chooses it", () => {
    const storage = new MemoryStorage();
    const preferences = new Preferences(storage);

    preferences.saveCustomTheme(CUSTOM_THEME);

    expect(preferences.store.getState().theme).toEqual({ kind: "custom" });
    expect(preferences.store.getState().customTheme).toBe(CUSTOM_THEME);
    expect(new Preferences(storage).store.getState().customTheme).toEqual(CUSTOM_THEME);
  });

  it("keeps the saved theme when a preset is chosen, and can choose it again", () => {
    const storage = new MemoryStorage();
    const preferences = new Preferences(storage);
    preferences.saveCustomTheme(CUSTOM_THEME);

    preferences.setTheme({ kind: "preset", id: "midnight" });
    const reopened = new Preferences(storage);

    expect(reopened.store.getState().customTheme).toEqual(CUSTOM_THEME);
    reopened.setTheme({ kind: "custom" });
    expect(new Preferences(storage).store.getState().theme).toEqual({
      kind: "custom",
    });
  });

  it("goes back to following the system", () => {
    const preferences = new Preferences(new MemoryStorage());
    preferences.setTheme({ kind: "preset", id: "midnight" });

    preferences.setTheme({ kind: "system" });

    expect(preferences.store.getState().theme).toEqual({ kind: "system" });
  });

  it("works on without a storage that refuses to be written", () => {
    const storage = new MemoryStorage();
    storage.failingWrites = true;
    const preferences = new Preferences(storage);

    preferences.setSpeed("slow");
    preferences.setTheme({ kind: "preset", id: "high-contrast" });

    expect(preferences.store.getState().speed).toBe("slow");
    expect(preferences.store.getState().theme).toEqual({
      kind: "preset",
      id: "high-contrast",
    });
    expect(storage.items.size).toBe(0);
  });

  it("tells subscribers about a change", () => {
    const preferences = new Preferences(null);
    const { result } = renderHook(() =>
      usePreferences(preferences, (state) => state.theme),
    );

    act(() => {
      preferences.setTheme({ kind: "preset", id: "midnight" });
    });

    expect(result.current).toEqual({ kind: "preset", id: "midnight" });
    expect(getThemePreset("midnight").id).toBe("midnight");
  });
});

describe("speedFactor", () => {
  it.each([
    ["slow", 1.5],
    ["normal", 1],
    ["fast", 0.5],
  ] as const)("times %s animations by %d", (speed, factor) => {
    expect(speedFactor(speed)).toBe(factor);
  });
});

describe("reduced motion", () => {
  it("reads the system setting, and follows its changes", () => {
    const { result } = renderHook(() => usePrefersReducedMotion());

    expect(result.current).toBe(false);
    expect(prefersReducedMotion()).toBe(false);
    act(() => {
      setPrefersReducedMotion(true);
    });

    expect(result.current).toBe(true);
    expect(prefersReducedMotion()).toBe(true);
  });
});

describe("the new game's memory (BG-68)", () => {
  const LAST = {
    opponent: { kind: "bot", id: "bot-td-1ply" },
    difficulty: "hard",
    format: "money",
    length: 9,
    jacoby: true,
  } as const;

  it("starts with a 5-point match and no opponent chosen yet", () => {
    expect(new Preferences(null).store.getState().newGame).toEqual({
      opponent: null,
      difficulty: null,
      format: "match",
      length: 5,
      jacoby: false,
    });
  });

  it("keeps the last game in storage, and reads it back in a new page", () => {
    const storage = new MemoryStorage();
    new Preferences(storage).setNewGame(LAST);

    expect(storedJson(storage)).toMatchObject({ version: 1, newGame: LAST });
    expect(new Preferences(storage).store.getState().newGame).toEqual(LAST);
  });

  it("keeps hot-seat as the last opponent, and leaves the other preferences alone", () => {
    const storage = new MemoryStorage();
    const preferences = new Preferences(storage);
    preferences.setSpeed("fast");
    preferences.setNewGame({ ...LAST, opponent: { kind: "hot_seat" } });

    const reopened = new Preferences(storage).store.getState();
    expect(reopened.newGame.opponent).toEqual({ kind: "hot_seat" });
    expect(reopened.speed).toBe("fast");
  });

  it("reads a storage written before the new game was remembered", () => {
    const storage = stored({ version: 1, speed: "slow", sound: false });

    expect(new Preferences(storage).store.getState()).toMatchObject({
      speed: "slow",
      sound: false,
      announceCommentary: true,
      newGame: DEFAULT_NEW_GAME,
    });
  });

  it("tells subscribers about a new game, and works on without a writable storage", () => {
    const storage = new MemoryStorage();
    storage.failingWrites = true;
    const preferences = new Preferences(storage);
    const seen: unknown[] = [];
    preferences.store.subscribe((state) => seen.push(state.newGame));

    preferences.setNewGame(LAST);

    expect(seen).toEqual([LAST]);
    expect(preferences.store.getState().newGame).toEqual(LAST);
  });
});

describe("parseNewGame", () => {
  it("reads a whole valid choice", () => {
    expect(
      parseNewGame({
        opponent: { kind: "bot", id: "bot-random" },
        difficulty: "easy",
        format: "match",
        length: 64,
        jacoby: false,
      }),
    ).toEqual({
      opponent: { kind: "bot", id: "bot-random" },
      difficulty: "easy",
      format: "match",
      length: 64,
      jacoby: false,
    });
  });

  it.each([null, "text", 3, [], undefined])("takes the defaults for %j", (value) => {
    expect(parseNewGame(value)).toEqual(DEFAULT_NEW_GAME);
  });

  it("drops each bad part on its own and keeps the others", () => {
    expect(
      parseNewGame({
        opponent: { kind: "bot", id: "" },
        difficulty: "impossible",
        format: "money",
        length: 65,
        jacoby: "yes",
      }),
    ).toEqual({ ...DEFAULT_NEW_GAME, format: "money" });
    expect(
      parseNewGame({ opponent: { kind: "robot" }, length: 2.5, jacoby: true }),
    ).toEqual({
      ...DEFAULT_NEW_GAME,
      jacoby: true,
    });
  });

  it("accepts no opponent and no difficulty as stored nulls", () => {
    expect(parseNewGame({ opponent: null, difficulty: null })).toEqual(
      DEFAULT_NEW_GAME,
    );
  });
});

describe("Preferences and the announcement of commentary (BG-69)", () => {
  it("announces by default, and keeps the choice to stop", () => {
    const storage = new MemoryStorage();
    const preferences = new Preferences(storage);
    expect(preferences.store.getState().announceCommentary).toBe(true);

    preferences.setAnnounceCommentary(false);

    expect(preferences.store.getState().announceCommentary).toBe(false);
    expect(storedJson(storage)).toMatchObject({ announceCommentary: false });
    expect(new Preferences(storage).store.getState().announceCommentary).toBe(false);
  });

  it("falls back to announcing when the stored value is not a boolean, or absent", () => {
    for (const announceCommentary of ["no", 0, null, undefined]) {
      const storage = stored({ version: 1, announceCommentary });

      expect(new Preferences(storage).store.getState().announceCommentary).toBe(true);
    }
  });
});
