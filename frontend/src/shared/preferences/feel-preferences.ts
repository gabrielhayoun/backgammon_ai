import { z } from "zod";
import { createStore, type StoreApi } from "zustand/vanilla";

import type { ReadonlyStore } from "../store/readonly-store";

/** How fast the board animates (BG-28): a factor of the base durations. */
export type AnimationSpeed = "slow" | "normal" | "fast";

/** The speeds, slowest first, as the settings offer them. */
export const ANIMATION_SPEEDS: readonly AnimationSpeed[] = Object.freeze([
  "slow",
  "normal",
  "fast",
]);

/** How the game feels: the animation speed, and whether sound effects play. */
export interface Feel {
  readonly speed: AnimationSpeed;
  readonly sound: boolean;
}

/** Normal speed, with sound. */
export const DEFAULT_FEEL: Feel = Object.freeze({ speed: "normal", sound: true });

/** Where the preferences are kept until they sync with the server in M3. */
export const FEEL_STORAGE_KEY = "bg.feel.v1";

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

const STORED_FEEL = z.object({
  speed: z.enum(["slow", "normal", "fast"]),
  sound: z.boolean(),
});

/**
 * The factor a speed applies to the animations' base durations.
 *
 * @param speed - A speed.
 * @returns 1.5 for slow, 1 for normal, 0.5 for fast.
 */
export function speedFactor(speed: AnimationSpeed): number {
  return FACTORS[speed];
}

function readFeel(storage: KeyValueStorage | null): Feel {
  try {
    const text = storage?.getItem(FEEL_STORAGE_KEY) ?? null;
    if (text === null) {
      return DEFAULT_FEEL;
    }
    const parsed = STORED_FEEL.safeParse(JSON.parse(text));
    return parsed.success ? parsed.data : DEFAULT_FEEL;
  } catch {
    // Blocked storage or text that is not JSON: the defaults.
    return DEFAULT_FEEL;
  }
}

/**
 * The player's animation and sound preferences (BG-28), in a Zustand vanilla store
 * (TY712) kept in `localStorage` until preferences sync with the server in M3. What the
 * storage holds is read with Zod (TY405); a storage that is missing, blocked or full is
 * ignored, and the preferences still change for this page.
 */
export class FeelPreferences {
  readonly store: ReadonlyStore<Feel>;
  readonly #store: StoreApi<Feel>;
  readonly #storage: KeyValueStorage | null;

  /**
   * Reads the stored preferences.
   *
   * @param storage - Where they are kept, or `null` to keep them for this page only.
   */
  constructor(storage: KeyValueStorage | null) {
    this.#storage = storage;
    this.#store = createStore<Feel>()(() => readFeel(storage));
    this.store = this.#store;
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

  #save(feel: Feel): void {
    this.#store.setState(feel, true);
    try {
      this.#storage?.setItem(FEEL_STORAGE_KEY, JSON.stringify(feel));
    } catch {
      // A full or blocked storage: the change holds for this page.
    }
  }
}
