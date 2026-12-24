import { useId, useReducer, useState } from "react";

import {
  deriveCustomTheme,
  fieldOf,
  getThemePreset,
  isDraftDirty,
  isDraftSaveable,
  isThemePresetId,
  resolveThemeChoice,
  startThemeDraft,
  THEME_PRESETS,
  type ThemeIssue,
  type ThemeParseResult,
  themeDraftReducer,
  type ThemeV1,
} from "../../domain/theme";
import { type Preferences, usePreferences } from "../../shared/preferences";
import { usePreferredColorScheme } from "../../shared/theme";
import { BackgroundFields } from "./BackgroundFields";
import { ContrastPanel } from "./ContrastPanel";
import { ExchangePanel } from "./ExchangePanel";
import { SelectInput, TextInput } from "./FormFields";
import { type PreviewVision, PreviewPanel } from "./PreviewPanel";
import { buttonClass } from "./styles";
import { labelOfPath } from "./token-labels";
import { TokenGroups } from "./TokenGroups";

/** Props of {@link ThemeEditorPage}. */
export interface ThemeEditorPageProps {
  /** The page's preferences: the editor starts from, and saves to, the custom theme. */
  readonly preferences: Preferences;
  /** The address a shared link opens, without its fragment. */
  readonly shareBase: string;
  /**
   * What the address's fragment carried: a theme to start from, or the issues that
   * refuse it; `null` when it carried none. The page starts from it once, so the route
   * gives the page a new key when the fragment changes.
   */
  readonly imported: ThemeParseResult | null;
}

const PANEL = "grid gap-3 rounded-2xl border border-ui-border bg-ui-surface px-4 py-4";
const MAX_LISTED_ISSUES = 10;
const SAVED_SOURCE = "saved";
const IMPORTED_SOURCE = "imported";

type Notice =
  | { readonly kind: "imported"; readonly name: string; readonly origin: string }
  | { readonly kind: "refused"; readonly issues: readonly ThemeIssue[] };

function noticeOf(result: ThemeParseResult, origin: string): Notice {
  return result.ok
    ? { kind: "imported", name: result.theme.name, origin }
    : { kind: "refused", issues: result.issues };
}

function NoticeView({ notice }: { readonly notice: Notice | null }) {
  if (notice === null) {
    return null;
  }
  if (notice.kind === "imported") {
    return (
      <p role="status" className={PANEL}>
        Opened &ldquo;{notice.name}&rdquo; from {notice.origin}. It is not saved yet:
        change it if you like, then press Save.
      </p>
    );
  }
  return (
    <div role="alert" className={PANEL}>
      <p className="font-semibold">The theme was not imported:</p>
      <ul className="list-disc pl-5">
        {notice.issues.slice(0, MAX_LISTED_ISSUES).map((issue) => (
          <li key={`${issue.path}:${issue.message}`}>
            <code>{issue.path}</code> {issue.message}
          </li>
        ))}
      </ul>
      {notice.issues.length > MAX_LISTED_ISSUES ? (
        <p>and {notice.issues.length - MAX_LISTED_ISSUES} more.</p>
      ) : null}
    </div>
  );
}

/**
 * The theme editor (BG-43, UF-07): start from a preset, your saved theme or an imported
 * one; edit the name, every colour token by group and the page background; watch the live
 * preview, with a colour-blind simulation; read the contrast warnings; save the theme in
 * this browser, or share it as a file or a link. The draft is a pure reducer in the
 * domain (TY715), every edit and every import goes through `parseTheme`, and the page
 * keeps the player's own theme while the preview wears the draft's.
 */
export function ThemeEditorPage({
  preferences,
  shareBase,
  imported,
}: ThemeEditorPageProps) {
  const saveHelpId = useId();
  const scheme = usePreferredColorScheme();
  const savedTheme = usePreferences(preferences, (state) => state.customTheme);
  const [draft, dispatch] = useReducer(themeDraftReducer, undefined, () => {
    const { theme: choice, customTheme } = preferences.store.getState();
    return startThemeDraft(
      imported?.ok === true
        ? imported.theme
        : (customTheme ??
            deriveCustomTheme(resolveThemeChoice(choice, customTheme, scheme))),
    );
  });
  const [source, setSource] = useState<string>(() => {
    const { theme: choice, customTheme } = preferences.store.getState();
    if (imported?.ok === true) {
      return IMPORTED_SOURCE;
    }
    if (customTheme !== null) {
      return SAVED_SOURCE;
    }
    return choice.kind === "preset"
      ? choice.id
      : scheme === "dark"
        ? "midnight"
        : "classic-tournament";
  });
  const [importedTheme, setImportedTheme] = useState<ThemeV1 | null>(
    imported?.ok === true ? imported.theme : null,
  );
  const [vision, setVision] = useState<PreviewVision>("normal");
  const [notice, setNotice] = useState<Notice | null>(() =>
    imported === null ? null : noticeOf(imported, "a link"),
  );

  const saveable = isDraftSaveable(draft);
  const invalidLabels = Object.entries(draft.fields)
    .filter(([, field]) => field.message !== null)
    .map(([path]) => labelOfPath(path));
  const saved = savedTheme === draft.theme;

  const sourceOptions = [
    ...(savedTheme === null ? [] : [{ value: SAVED_SOURCE, name: "Your saved theme" }]),
    ...(importedTheme === null
      ? []
      : [{ value: IMPORTED_SOURCE, name: "The imported theme" }]),
    ...THEME_PRESETS.map((preset) => ({ value: preset.id, name: preset.theme.name })),
  ];

  function startFrom(key: string): void {
    const theme = (() => {
      if (key === SAVED_SOURCE) {
        return savedTheme;
      }
      if (key === IMPORTED_SOURCE) {
        return importedTheme;
      }
      return isThemePresetId(key) ? deriveCustomTheme(getThemePreset(key).theme) : null;
    })();
    if (theme !== null) {
      setSource(key);
      dispatch({ type: "load", theme });
    }
  }

  function importResult(result: ThemeParseResult): void {
    setNotice(noticeOf(result, "what you imported"));
    if (result.ok) {
      setImportedTheme(result.theme);
      setSource(IMPORTED_SOURCE);
      dispatch({ type: "load", theme: result.theme });
    }
  }

  return (
    <div className="grid gap-4">
      <header className={`${PANEL} mx-4 gap-1 px-6 sm:mx-0`}>
        <h1 className="text-[length:clamp(1.75rem,5vw,2.75rem)] leading-tight font-bold">
          Theme editor
        </h1>
        <p className="text-ui-text-muted">
          Design your own theme and see it on the board as you go. It is saved in this
          browser only; share it as a file or a link to use it elsewhere.
        </p>
      </header>
      <div className="mx-4 grid gap-4 sm:mx-0">
        <NoticeView notice={notice} />
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,26rem)] lg:items-start">
          <div className="grid gap-4 lg:order-2 lg:sticky lg:top-4">
            <div className={PANEL}>
              <PreviewPanel
                theme={draft.theme}
                vision={vision}
                onVisionChange={setVision}
              />
            </div>
            <div className={PANEL}>
              <p className="font-semibold" role="status">
                {saved ? "Saved: this theme applies everywhere." : null}
                {!saved && isDraftDirty(draft) ? "Unsaved changes." : null}
              </p>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className={buttonClass(true)}
                  disabled={!saveable}
                  aria-describedby={saveable ? undefined : saveHelpId}
                  onClick={() => {
                    preferences.saveCustomTheme(draft.theme);
                  }}
                >
                  Save theme
                </button>
                <button
                  type="button"
                  className={buttonClass(false)}
                  disabled={
                    !isDraftDirty(draft) && Object.keys(draft.fields).length === 0
                  }
                  onClick={() => {
                    dispatch({ type: "reset" });
                  }}
                >
                  Reset
                </button>
              </div>
              {saveable ? null : (
                <p id={saveHelpId} className="text-sm">
                  Fix these fields to save: {invalidLabels.join(", ")}.
                </p>
              )}
            </div>
            <div className={PANEL}>
              <ContrastPanel theme={draft.theme} />
            </div>
          </div>
          <div className="grid gap-4 lg:order-1">
            <div className={PANEL}>
              <SelectInput
                label="Start from"
                value={source}
                options={sourceOptions}
                onChange={startFrom}
              />
              <TextInput
                label="Theme name"
                value={draft.theme.name}
                field={fieldOf(draft, ["name"])}
                onChange={(text) => {
                  dispatch({ type: "edit", path: ["name"], text });
                }}
              />
            </div>
            <TokenGroups draft={draft} onAction={dispatch} />
            <BackgroundFields draft={draft} onAction={dispatch} />
            <div className={PANEL}>
              <ExchangePanel
                theme={draft.theme}
                shareBase={shareBase}
                onImport={importResult}
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
