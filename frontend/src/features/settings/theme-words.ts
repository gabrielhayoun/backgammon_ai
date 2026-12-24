import type { ThemePresetId } from "../../domain/theme";

/** One line on what each preset looks like, shown under its name in the picker. */
export const PRESET_DESCRIPTIONS: Readonly<Record<ThemePresetId, string>> =
  Object.freeze({
    "classic-tournament": "Green felt with cream and black points.",
    "walnut-and-brass": "Walnut wood with brass and cream points.",
    midnight: "A dark blue board with violet and blue points.",
    "nordic-minimal": "A pale, quiet board with grey and green points.",
    "colour-blind-safe":
      "Orange and blue checkers that a dot and a cross tell apart as well.",
    "high-contrast": "Every colour at least 7:1 against what it sits on.",
  });

/** The name and the description of the picker's first option. */
export const SYSTEM_OPTION = Object.freeze({
  name: "Match my system",
  description:
    "Classic Tournament when your system is light, Midnight when it is dark.",
});
