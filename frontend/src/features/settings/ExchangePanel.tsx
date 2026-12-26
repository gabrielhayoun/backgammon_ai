import { useId, useState } from "react";

import {
  formatThemeJson,
  parseThemeImport,
  parseThemeJson,
  type ThemeParseResult,
  themeLinkFragment,
  type ThemeV1,
} from "../../domain/theme";
import { copyText, downloadTextFile } from "../../shared/platform";
import { buttonClass, FOCUS } from "./styles";

/** Props of {@link ExchangePanel}. */
export interface ExchangePanelProps {
  /** The theme being edited: what is exported. */
  readonly theme: ThemeV1;
  /** The address the link opens, without its fragment, such as `https://…/settings/theme`. */
  readonly shareBase: string;
  /** Called with what an import read: the theme, or the issues that refuse it. */
  readonly onImport: (result: ThemeParseResult) => void;
}

type CopyOutcome = "copied" | "failed" | null;

function fileNameOf(theme: ThemeV1): string {
  const slug = theme.name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return `${slug === "" ? "theme" : slug}.theme.json`;
}

/**
 * Export and import (BG-43): a theme leaves the browser only as a JSON file or a link
 * that the player shares (ADR-010), and enters through `parseTheme` like any untrusted
 * data. The link, which carries the theme in the URL's fragment, is shown in a read-only
 * field as well as copied, so it can be taken by hand.
 */
export function ExchangePanel({ theme, shareBase, onImport }: ExchangePanelProps) {
  const headingId = useId();
  const fileId = useId();
  const pasteId = useId();
  const linkId = useId();
  const [pasted, setPasted] = useState("");
  const [copy, setCopy] = useState<CopyOutcome>(null);
  const link = `${shareBase}${themeLinkFragment(theme)}`;

  async function importFile(file: File): Promise<void> {
    onImport(parseThemeJson(await file.text()));
  }

  async function copyLink(): Promise<void> {
    setCopy((await copyText(link)) ? "copied" : "failed");
  }

  return (
    <section aria-labelledby={headingId} className="grid gap-3">
      <h2 id={headingId} className="text-xl font-bold">
        Share and import
      </h2>
      <div className="grid gap-1">
        <label htmlFor={linkId} className="text-sm font-semibold">
          Link to this theme
        </label>
        <input
          id={linkId}
          type="text"
          readOnly
          value={link}
          className={`rounded-md border border-ui-border bg-ui-surface px-2 py-1 font-mono text-sm ${FOCUS}`}
        />
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className={buttonClass(false)}
            onClick={() => {
              void copyLink();
            }}
          >
            Copy link
          </button>
          <button
            type="button"
            className={buttonClass(false)}
            onClick={() => {
              downloadTextFile(
                fileNameOf(theme),
                formatThemeJson(theme),
                "application/json",
              );
            }}
          >
            Download JSON
          </button>
          <span role="status" className="text-sm">
            {copy === "copied" ? "Link copied." : null}
            {copy === "failed"
              ? "The browser did not copy it: select the link and copy it by hand."
              : null}
          </span>
        </div>
      </div>
      <div className="grid gap-1">
        <label htmlFor={fileId} className="text-sm font-semibold">
          Import a theme file
        </label>
        <input
          id={fileId}
          type="file"
          accept=".json,application/json"
          className={`w-full min-w-0 text-sm ${FOCUS}`}
          onChange={(event) => {
            const file = event.target.files?.item(0);
            if (file !== null && file !== undefined) {
              void importFile(file);
            }
            // The same file can be chosen again after a refusal.
            event.target.value = "";
          }}
        />
      </div>
      <div className="grid gap-1">
        <label htmlFor={pasteId} className="text-sm font-semibold">
          Paste a theme (JSON) or a link
        </label>
        <textarea
          id={pasteId}
          rows={4}
          value={pasted}
          spellCheck={false}
          className={`rounded-md border border-ui-border bg-ui-surface px-2 py-1 font-mono text-sm ${FOCUS}`}
          onChange={(event) => {
            setPasted(event.target.value);
          }}
        />
        <button
          type="button"
          className={`${buttonClass(false)} justify-self-start`}
          onClick={() => {
            onImport(parseThemeImport(pasted));
          }}
        >
          Import pasted text
        </button>
      </div>
    </section>
  );
}
