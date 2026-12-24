import { useId, useState } from "react";

import {
  CONTRAST_MINIMUMS,
  type ContrastCheck,
  type ContrastLevel,
  checkThemeContrast,
  type ThemeV1,
} from "../../domain/theme";
import { FOCUS } from "./styles";
import { TOKEN_LABELS } from "./token-labels";

/** Props of {@link ContrastPanel}. */
export interface ContrastPanelProps {
  /** The theme being edited, as it is: never the simulated one. */
  readonly theme: ThemeV1;
}

const LEVEL_NAMES: Readonly<Record<ContrastLevel, string>> = Object.freeze({
  standard: `Standard (WCAG AA): text ${String(CONTRAST_MINIMUMS.standard.text)}:1, other marks ${String(CONTRAST_MINIMUMS.standard.graphic)}:1`,
  enhanced: `Enhanced: ${String(CONTRAST_MINIMUMS.enhanced.text)}:1 for everything`,
});

const LEVELS: readonly ContrastLevel[] = Object.freeze(["standard", "enhanced"]);

const PERCENT = 100;

/**
 * Writes a contrast ratio with two decimals, cut down, never rounded up: a ratio of
 * 4.496 must not read as the 4.5 it misses.
 */
function formatRatio(ratio: number): string {
  return `${(Math.floor(ratio * PERCENT) / PERCENT).toFixed(2)}:1`;
}

function tokenList(tokens: ContrastCheck["foreground"]): string {
  return tokens.map((id) => `${TOKEN_LABELS[id]} (${id})`).join(" or ");
}

function CheckItem({ check }: { readonly check: ContrastCheck }) {
  return (
    <li className="grid gap-0.5 rounded-lg border border-ui-border p-2">
      <span className="font-semibold">
        {check.passes ? "Passes" : "Fails"}: {check.description}
      </span>
      <span>
        Ratio {formatRatio(check.ratio)}, needs {formatRatio(check.minimum)}.
      </span>
      <span className="text-sm text-ui-text-muted">
        {tokenList(check.foreground)} on {TOKEN_LABELS[check.background]} (
        {check.background}).
      </span>
    </li>
  );
}

/**
 * The contrast panel (BG-43): the checks of `checkThemeContrast` on the edited theme,
 * with every failing one listed as a warning: its ratio, the minimum it misses and the
 * tokens involved (WCAG 2.x ratios). A warning never blocks saving. "Fails" is written
 * out, so a warning never relies on colour alone (TY722).
 */
export function ContrastPanel({ theme }: ContrastPanelProps) {
  const headingId = useId();
  const levelName = useId();
  const [level, setLevel] = useState<ContrastLevel>("standard");
  const checks = checkThemeContrast(theme, level);
  const failing = checks.filter((check) => !check.passes);
  const passing = checks.filter((check) => check.passes);
  return (
    <section aria-labelledby={headingId} className="grid gap-2">
      <h2 id={headingId} className="text-xl font-bold">
        Contrast
      </h2>
      <fieldset className="grid gap-1">
        <legend className="font-semibold">Check against</legend>
        {LEVELS.map((option) => (
          <label key={option} className="flex items-center gap-2">
            <input
              type="radio"
              name={levelName}
              checked={level === option}
              className={FOCUS}
              onChange={() => {
                setLevel(option);
              }}
            />
            {LEVEL_NAMES[option]}
          </label>
        ))}
      </fieldset>
      <p className="font-semibold">
        {failing.length === 0
          ? `All ${String(checks.length)} checks pass.`
          : `${String(failing.length)} of ${String(checks.length)} checks fail.`}
      </p>
      {failing.length === 0 ? null : (
        <ul aria-label="Contrast warnings" className="grid gap-2">
          {failing.map((check) => (
            <CheckItem key={check.id} check={check} />
          ))}
        </ul>
      )}
      <details>
        <summary className={`cursor-pointer font-semibold ${FOCUS}`}>
          Checks that pass ({passing.length})
        </summary>
        <ul aria-label="Contrast checks that pass" className="mt-2 grid gap-2">
          {passing.map((check) => (
            <CheckItem key={check.id} check={check} />
          ))}
        </ul>
      </details>
    </section>
  );
}
