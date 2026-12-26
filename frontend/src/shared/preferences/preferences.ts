import { z } from "zod";
import { createStore, type StoreApi } from "zustand/vanilla";

import {
  parseThemeChoice,
  parseTheme,
  SYSTEM_THEME_CHOICE,
  type ThemeChoice,
  type ThemeV1,
} from "../../domain/theme";
import type { ReadonlyStore } from "../store/readonly-store";
import { DEFAULT_NEW_GAME, type NewGamePreferences, parseNewGame } from "./new-game";

/** How fast the board animates (BG-28): a factor of the base durations. */
export type AnimationSpeed = "slow" | "normal" | "fast";

/** The speeds, slowest first, as the settings offer them. */
export const ANIMATION_SPEEDS: readonly AnimationSpeed[] = Object.freeze([
  "slow",
  "normal",
  "fast",
]);

/**
 * What the player prefers on this device (BG-42): the theme, the animation speed and
 * whether sound effects play; and (BG-68) what the new-game page remembers.
 */
export interface PreferencesState {
  /** The theme the player chose: the system's default, a preset or their own. */
  readonly theme: ThemeChoice;
  /**
   * The theme the player designed and saved (BG-43), or `null`. It stays here while a
   * preset is chosen, so choosing a preset does not delete it.
   */
  readonly customTheme: ThemeV1 | null;
  readonly speed: AnimationSpeed;
  readonly sound: boolean;
  /**
   * Whether the room's live region announces what the bots say (BG-69); the lines are
   * listed either way.
   */
  readonly announceCommentary: boolean;
  /** The last opponent, difficulty and format of a new game (BG-68). */
  readonly newGame: NewGamePreferences;
}

/** Follow the system's theme, at normal speed, with sound, and the first new game. */
export const DEFAULT_PREFERENCES: PreferencesState = Object.freeze({
  theme: SYSTEM_THEME_CHOICE,
  customTheme: null,
  speed: "normal",
  sound: true,
  announceCommentary: true,
  newGame: DEFAULT_NEW_GAME,
});

/** Where the preferences are kept, in the browser's `localStorage` (ADR-010). */
export const PREFERENCES_STORAGE_KEY = "bg.preferences.v1";

/** The `version` of what is stored; a stored value of another version is ignored. */
export const PREFERENCES_VERSION = 1;

/** The part of `localStorage` the preferences use. */
export interface KeyValueStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

const FACTORS: Readonly<Record<AnimationSpeed, number>> = Object.freeze({
  slow: 1.5,
  normal: 1,
  fast: 0.5,
});

// The stored text is untrusted (TY405): the envelope is checked first, then each part on
// its own, so a bad part falls back alone and the others stay.
const STORED_ENVELOPE = z.object({
  version: z.literal(PREFERENCES_VERSION),
  theme: z.unknown().optional(),
  customTheme: z.unknown().optional(),
  speed: z.unknown().optional(),
  sound: z.unknown().optional(),
  announceCommentary: z.unknown().optional(),
  newGame: z.unknown().optional(),
});
const STORED_SPEED = z.enum(["slow", "normal", "fast"]);
const STORED_SOUND = z.boolean();
const STORED_ANNOUNCE = z.boolean();

/**
 * The factor a speed applies to the animations' base durations.
 *
 * @param speed - A speed.
 * @returns 1.5 for slow, 1 for normal, 0.5 for fast.
 */
export function speedFactor(speed: AnimationSpeed): number {
  return FACTORS[speed];
}

function parseStored(text: string): PreferencesState {
  const envelope = STORED_ENVELOPE.safeParse(JSON.parse(text));
  if (!envelope.success) {
    return DEFAULT_PREFERENCES;
  }
  const { theme, customTheme, speed, sound, announceCommentary, newGame } =
    envelope.data;
  const parsedTheme =
    customTheme === null || customTheme === undefined
      ? undefined
      : parseTheme(customTheme);
  const saved = parsedTheme?.ok === true ? parsedTheme.theme : null;
  const choice = parseThemeChoice(theme) ?? SYSTEM_THEME_CHOICE;
  const speedResult = STORED_SPEED.safeParse(speed);
  const soundResult = STORED_SOUND.safeParse(sound);
  const announceResult = STORED_ANNOUNCE.safeParse(announceCommentary);
  return {
    // A custom choice needs the theme it refers to.
    theme: choice.kind === "custom" && saved === null ? SYSTEM_THEME_CHOICE : choice,
    customTheme: saved,
    speed: speedResult.success ? speedResult.data : DEFAULT_PREFERENCES.speed,
    sound: soundResult.success ? soundResult.data : DEFAULT_PREFERENCES.sound,
    announceCommentary: announceResult.success
      ? announceResult.data
      : DEFAULT_PREFERENCES.announceCommentary,
    newGame: parseNewGame(newGame),
  };
}

function readPreferences(storage: KeyValueStorage | null): PreferencesState {
  try {
    const text = storage?.getItem(PREFERENCES_STORAGE_KEY) ?? null;
    return text === null ? DEFAULT_PREFERENCES : parseStored(text);
  } catch {
    // Blocked storage or text that is not JSON: the defaults.
    return DEFAULT_PREFERENCES;
  }
}

/**
 * The player's preferences on this device (BG-42): the theme, the animation speed, the
 * sound, whether commentary is announced (BG-69) and the last new game (BG-68), in a Zustand vanilla store (TY712) kept in `localStorage`. Nothing goes to
 * the server (ADR-010): another browser, or a cleared site, starts from the defaults.
 * What the storage holds is parsed (TY405), each part on its own, with the theme going
 * through `parseTheme`; a storage that is missing, blocked or full is ignored, and the
 * preferences still change for this page.
 */
export class Preferences {
  readonly store: ReadonlyStore<PreferencesState>;
  readonly #store: StoreApi<PreferencesState>;
  readonly #storage: KeyValueStorage | null;

  /**
   * Reads the stored preferences.
   *
   * @param storage - Where they are kept, or `null` to keep them for this page only.
   */
  constructor(storage: KeyValueStorage | null) {
    this.#storage = storage;
    this.#store = createStore<PreferencesState>()(() => readPreferences(storage));
    this.store = this.#store;
  }

  /**
   * Chooses the theme to wear; the saved custom theme is kept.
   *
   * @param theme - The system's default, a preset, or the saved custom theme.
   */
  setTheme(theme: ThemeChoice): void {
    this.#save({ ...this.#store.getState(), theme });
  }

  /**
   * Saves the player's own theme and chooses it.
   *
   * @param theme - A parsed theme, such as the editor's draft.
   */
  saveCustomTheme(theme: ThemeV1): void {
    this.#save({
      ...this.#store.getState(),
      theme: { kind: "custom" },
      customTheme: theme,
    });
  }

  /**
   * Changes the animation speed.
   *
   * @param speed - The new speed.
   */
  setSpeed(speed: AnimationSpeed): void {
    this.#save({ ...this.#store.getState(), speed });
  }

  /**
   * Turns the sound effects on or off.
   *
   * @param sound - Whether they play.
   */
  setSound(sound: boolean): void {
    this.#save({ ...this.#store.getState(), sound });
  }

  /**
   * Turns the announcement of the bots' commentary on or off (BG-69).
   *
   * @param announceCommentary - Whether the live region announces new lines.
   */
  setAnnounceCommentary(announceCommentary: boolean): void {
    this.#save({ ...this.#store.getState(), announceCommentary });
  }

  /**
   * Remembers what the last game was played with.
   *
   * @param newGame - The opponent, difficulty and format of a game that started.
   */
  setNewGame(newGame: NewGamePreferences): void {
    this.#save({ ...this.#store.getState(), newGame });
  }

  #save(state: PreferencesState): void {
    this.#store.setState(state, true);
    try {
      this.#storage?.setItem(
        PREFERENCES_STORAGE_KEY,
        JSON.stringify({ version: PREFERENCES_VERSION, ...state }),
      );
    } catch {
      // A full or blocked storage: the change holds for this page.
    }
  }
}
