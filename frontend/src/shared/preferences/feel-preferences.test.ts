import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { setPrefersReducedMotion } from "../../test/match-media";
import {
  DEFAULT_FEEL,
  FEEL_STORAGE_KEY,
  FeelPreferences,
  type KeyValueStorage,
  speedFactor,
} from "./feel-preferences";
import { prefersReducedMotion, usePrefersReducedMotion } from "./reduced-motion";

/** An in-memory storage (Z303), which can be made to throw like a blocked one. */
class MemoryStorage implements KeyValueStorage {
  readonly items = new Map<string, string>();
  failing = false;

  getItem(key: string): string | null {
    if (this.failing) {
      throw new DOMException("blocked", "SecurityError");
    }
    return this.items.get(key) ?? null;
  }

  setItem(key: string, value: string): void {
    if (this.failing) {
      throw new DOMException("full", "QuotaExceededError");
    }
    this.items.set(key, value);
  }
}

describe("FeelPreferences", () => {
  it("starts at Normal speed with sound, without storage", () => {
    expect(new FeelPreferences(null).store.getState()).toEqual({
      speed: "normal",
      sound: true,
    });
    expect(DEFAULT_FEEL).toEqual({ speed: "normal", sound: true });
  });

  it("keeps each change in storage, and reads it back", () => {
    const storage = new MemoryStorage();
    const preferences = new FeelPreferences(storage);

    preferences.setSpeed("fast");
    preferences.setSound(false);

    expect(preferences.store.getState()).toEqual({ speed: "fast", sound: false });
    expect(JSON.parse(storage.items.get(FEEL_STORAGE_KEY) ?? "")).toEqual({
      speed: "fast",
      sound: false,
    });
    expect(new FeelPreferences(storage).store.getState()).toEqual({
      speed: "fast",
      sound: false,
    });
  });

  it.each([
    { case: "text that is not JSON", stored: "{fast" },
    { case: "an unknown speed", stored: '{"speed":"warp","sound":true}' },
    { case: "a missing field", stored: '{"speed":"slow"}' },
  ])("falls back to the defaults on $case", ({ stored }) => {
    const storage = new MemoryStorage();
    storage.items.set(FEEL_STORAGE_KEY, stored);

    expect(new FeelPreferences(storage).store.getState()).toEqual(DEFAULT_FEEL);
  });

  it("works on without a storage that refuses to be read or written", () => {
    const storage = new MemoryStorage();
    storage.failing = true;
    const preferences = new FeelPreferences(storage);

    preferences.setSpeed("slow");

    expect(preferences.store.getState().speed).toBe("slow");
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
