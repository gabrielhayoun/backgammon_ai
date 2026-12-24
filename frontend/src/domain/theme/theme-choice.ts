import { z } from "zod";

import type { ColorScheme } from "./theme-css";
import {
  defaultThemePreset,
  getThemePreset,
  THEME_PRESET_IDS,
  type ThemePresetId,
} from "./theme-presets";
import type { ThemeV1 } from "./theme-schema";

/**
 * Which theme a player wants (BG-42): the system's default (Classic Tournament when the
 * system is light, Midnight when it is dark, ADR-008), one of the presets, or the
 * custom theme the player saved. The custom theme itself is kept beside the choice, so
 * choosing a preset does not delete it.
 */
export type ThemeChoice =
  | { readonly kind: "system" }
  | { readonly kind: "preset"; readonly id: ThemePresetId }
  | { readonly kind: "custom" };

/** The choice of a player who has not chosen: follow the system. */
export const SYSTEM_THEME_CHOICE: ThemeChoice = Object.freeze({ kind: "system" });

const THEME_CHOICE_SCHEMA = z.discriminatedUnion("kind", [
  z.strictObject({ kind: z.literal("system") }),
  z.strictObject({ kind: z.literal("preset"), id: z.enum(THEME_PRESET_IDS) }),
  z.strictObject({ kind: z.literal("custom") }),
]);

/**
 * Parses untrusted data, such as a stored choice, into a {@link ThemeChoice} (TY405).
 *
 * @param input - Any value; typically parsed JSON.
 * @returns The choice, or `undefined` when the value is not one: an unknown kind, an
 *   unknown preset, a stray field or not an object.
 */
export function parseThemeChoice(input: unknown): ThemeChoice | undefined {
  const result = THEME_CHOICE_SCHEMA.safeParse(input);
  return result.success ? Object.freeze(result.data) : undefined;
}

/**
 * Finds the theme to wear.
 *
 * @param choice - What the player chose.
 * @param customTheme - The player's saved theme, or `null` when there is none.
 * @param scheme - The system's light or dark setting.
 * @returns The preset or saved theme chosen; for the system choice, or a custom choice
 *   with no saved theme, the default of the system's scheme.
 */
export function resolveThemeChoice(
  choice: ThemeChoice,
  customTheme: ThemeV1 | null,
  scheme: ColorScheme,
): ThemeV1 {
  switch (choice.kind) {
    case "preset":
      return getThemePreset(choice.id).theme;
    case "custom":
      return customTheme ?? defaultThemePreset(scheme).theme;
    case "system":
      return defaultThemePreset(scheme).theme;
  }
}
