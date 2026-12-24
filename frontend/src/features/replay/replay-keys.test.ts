import { describe, expect, it } from "vitest";

import { CONTROLS, commandOfKey, SHORTCUTS } from "./replay-keys";

const NO_MODIFIERS = { shiftKey: false, ctrlKey: false, altKey: false, metaKey: false };

describe("commandOfKey", () => {
  it.each([
    { key: "ArrowLeft", shiftKey: false, command: "event back" },
    { key: "ArrowRight", shiftKey: false, command: "event forward" },
    { key: "ArrowLeft", shiftKey: true, command: "turn back" },
    { key: "ArrowRight", shiftKey: true, command: "turn forward" },
    { key: "PageUp", shiftKey: false, command: "game back" },
    { key: "PageDown", shiftKey: false, command: "game forward" },
    { key: "Home", shiftKey: false, command: "start" },
    { key: "End", shiftKey: false, command: "end" },
  ])("reads $key (shift: $shiftKey) as $command", ({ key, shiftKey, command }) => {
    const read = commandOfKey({ key, ...NO_MODIFIERS, shiftKey });

    expect(read).not.toBeNull();
    expect(read?.kind === "step" ? `${read.unit} ${read.direction}` : read?.kind).toBe(
      command,
    );
  });

  it.each([
    { key: "ArrowUp" },
    { key: "ArrowDown" },
    { key: "a" },
    { key: "Enter" },
    { key: " " },
    { key: "Tab" },
  ])("ignores $key", ({ key }) => {
    expect(commandOfKey({ key, ...NO_MODIFIERS })).toBeNull();
  });

  it.each(["ctrlKey", "altKey", "metaKey"] as const)(
    "leaves a key with %s to the browser",
    (modifier) => {
      expect(
        commandOfKey({ key: "ArrowLeft", ...NO_MODIFIERS, [modifier]: true }),
      ).toBeNull();
    },
  );
});

describe("CONTROLS", () => {
  it("lists the buttons from the start to the end, each with its key", () => {
    expect(CONTROLS.map((control) => control.label)).toEqual([
      "Start",
      "Previous game",
      "Previous turn",
      "Previous event",
      "Next event",
      "Next turn",
      "Next game",
      "End",
    ]);
    expect(CONTROLS.map((control) => control.shortcut)).toEqual([
      "Home",
      "PageUp",
      "Shift+ArrowLeft",
      "ArrowLeft",
      "ArrowRight",
      "Shift+ArrowRight",
      "PageDown",
      "End",
    ]);
  });

  it("gives each button the command its key reads as", () => {
    for (const control of CONTROLS) {
      const parts = control.shortcut.split("+");
      const key = parts.at(-1) ?? "";
      expect(
        commandOfKey({ key, ...NO_MODIFIERS, shiftKey: parts.includes("Shift") }),
      ).toEqual(control.command);
    }
  });
});

describe("SHORTCUTS", () => {
  it("explains each key in words", () => {
    expect(SHORTCUTS.map((shortcut) => shortcut.keys)).toEqual([
      "Left, Right",
      "Shift with Left, Right",
      "Page Up, Page Down",
      "Home, End",
    ]);
  });
});
