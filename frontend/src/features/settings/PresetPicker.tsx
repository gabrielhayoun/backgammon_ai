import { useId } from "react";

import {
  defaultThemePreset,
  type ThemeChoice,
  THEME_PRESETS,
  type ThemeV1,
} from "../../domain/theme";
import { type Preferences, usePreferences } from "../../shared/preferences";
import { usePreferredColorScheme } from "../../shared/theme";
import { PRESET_DESCRIPTIONS, SYSTEM_OPTION } from "./theme-words";
import { ThemeStrip } from "./ThemeStrip";

/** Props of {@link PresetPicker}. */
export interface PresetPickerProps {
  readonly preferences: Preferences;
}

interface ThemeOption {
  readonly key: string;
  readonly name: string;
  readonly description: string;
  /** The theme the strip shows. */
  readonly theme: ThemeV1;
  /** What choosing the option stores. */
  readonly choice: ThemeChoice;
}

const FOCUS =
  "has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ui-focus";

function sameChoice(first: ThemeChoice, second: ThemeChoice): boolean {
  if (first.kind === "preset" && second.kind === "preset") {
    return first.id === second.id;
  }
  return first.kind === second.kind;
}

/**
 * The theme picker (BG-42): a native radio group with "Match my system", the six presets
 * and, once the player has saved one, their own theme. Each option shows its colours,
 * its name and a line about it. Choosing one applies at once, through the preferences,
 * and stays after a reload.
 */
export function PresetPicker({ preferences }: PresetPickerProps) {
  const groupName = useId();
  const choice = usePreferences(preferences, (state) => state.theme);
  const customTheme = usePreferences(preferences, (state) => state.customTheme);
  const scheme = usePreferredColorScheme();
  const options: readonly ThemeOption[] = [
    {
      key: "system",
      ...SYSTEM_OPTION,
      theme: defaultThemePreset(scheme).theme,
      choice: { kind: "system" },
    },
    ...THEME_PRESETS.map((preset): ThemeOption => ({
      key: preset.id,
      name: preset.theme.name,
      description: PRESET_DESCRIPTIONS[preset.id],
      theme: preset.theme,
      choice: { kind: "preset", id: preset.id },
    })),
    ...(customTheme === null
      ? []
      : [
          {
            key: "custom",
            name: `Your theme: ${customTheme.name}`,
            description: "The theme you designed in the editor.",
            theme: customTheme,
            choice: { kind: "custom" },
          } satisfies ThemeOption,
        ]),
  ];
  return (
    <fieldset className="grid gap-2">
      <legend className="font-semibold">Choose a theme</legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {options.map((option) => (
          <ThemeOptionRow
            key={option.key}
            option={option}
            groupName={groupName}
            checked={sameChoice(choice, option.choice)}
            onChoose={() => {
              preferences.setTheme(option.choice);
            }}
          />
        ))}
      </div>
    </fieldset>
  );
}

interface ThemeOptionRowProps {
  readonly option: ThemeOption;
  readonly groupName: string;
  readonly checked: boolean;
  readonly onChoose: () => void;
}

function ThemeOptionRow({ option, groupName, checked, onChoose }: ThemeOptionRowProps) {
  const nameId = useId();
  const descriptionId = useId();
  return (
    <div
      className={`relative flex items-center gap-3 rounded-xl border-2 p-2 ${FOCUS} ${
        checked ? "border-ui-accent" : "border-ui-border"
      }`}
    >
      {/* The label's ::after covers the whole card, so a press anywhere chooses it. */}
      <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 after:absolute after:inset-0 after:content-['']">
        <input
          type="radio"
          // Above the label's overlay, so the radio itself takes its own presses.
          className="relative z-10"
          name={groupName}
          checked={checked}
          aria-labelledby={nameId}
          aria-describedby={descriptionId}
          onChange={onChoose}
        />
        <span className="grid">
          <span id={nameId} className="font-semibold">
            {option.name}
          </span>
          <span id={descriptionId} className="text-sm text-ui-text-muted">
            {option.description}
          </span>
        </span>
      </label>
      <ThemeStrip theme={option.theme} />
    </div>
  );
}
