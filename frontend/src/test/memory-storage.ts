import type { KeyValueStorage } from "../shared/preferences";

/**
 * An in-memory `localStorage` (Z303), which can be made to throw like a blocked or a full
 * one: `failingReads` makes `getItem` throw, `failingWrites` makes `setItem` throw.
 */
export class MemoryStorage implements KeyValueStorage {
  readonly items = new Map<string, string>();
  failingReads = false;
  failingWrites = false;

  getItem(key: string): string | null {
    if (this.failingReads) {
      throw new DOMException("blocked", "SecurityError");
    }
    return this.items.get(key) ?? null;
  }

  setItem(key: string, value: string): void {
    if (this.failingWrites) {
      throw new DOMException("full", "QuotaExceededError");
    }
    this.items.set(key, value);
  }
}
