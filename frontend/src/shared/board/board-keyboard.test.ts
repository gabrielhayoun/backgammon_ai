import { describe, expect, it } from "vitest";

import type { FocusMove } from "../../domain/board";
import { focusMoveOfKey } from "./board-keyboard";

describe("focusMoveOfKey", () => {
  it.each<[string, FocusMove]>([
    ["ArrowLeft", "left"],
    ["ArrowRight", "right"],
    ["ArrowUp", "up"],
    ["ArrowDown", "down"],
    ["Home", "rowStart"],
    ["End", "rowEnd"],
  ])("moves the focus with %s (%s)", (key, move) => {
    expect(focusMoveOfKey(key)).toBe(move);
  });

  it.each(["Enter", " ", "Tab", "PageUp", "a", "Escape"])(
    "leaves %o to the browser",
    (key) => {
      expect(focusMoveOfKey(key)).toBeUndefined();
    },
  );
});
