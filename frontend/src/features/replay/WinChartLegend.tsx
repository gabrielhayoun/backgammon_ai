import type { ReactNode } from "react";

function Swatch({ children }: { readonly children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 12"
      width={24}
      height={12}
      aria-hidden="true"
      className="shrink-0"
    >
      {children}
    </svg>
  );
}

/**
 * The chart's legend (BG-70): each line and mark in words, with a sample drawn the way the
 * chart draws it, so that nothing is said by colour alone (spec N004).
 */
export function WinChartLegend() {
  return (
    <ul
      aria-label="Legend"
      className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-ui-text-muted"
    >
      <li className="flex items-center gap-2">
        <Swatch>
          <line
            x1={1}
            x2={23}
            y1={6}
            y2={6}
            strokeWidth={2.5}
            className="stroke-ui-accent"
          />
        </Swatch>
        Chance to win (solid line)
      </li>
      <li className="flex items-center gap-2">
        <Swatch>
          <rect
            x={1}
            y={6}
            width={22}
            height={5}
            fillOpacity={0.18}
            className="fill-ui-accent"
          />
          <line
            x1={1}
            x2={23}
            y1={6}
            y2={6}
            strokeWidth={1.5}
            strokeDasharray="5 3"
            className="stroke-ui-text-muted"
          />
        </Swatch>
        Chance of a gammon or better (dashed line, shaded)
      </li>
      <li className="flex items-center gap-2">
        <Swatch>
          <line
            x1={12}
            x2={12}
            y1={1}
            y2={11}
            strokeWidth={1.5}
            strokeDasharray="1 4"
            strokeLinecap="round"
            className="stroke-ui-text-muted"
          />
        </Swatch>
        Start of a game (dotted line)
      </li>
      <li className="flex items-center gap-2">
        <Swatch>
          <path d="M12 1l5 5l-5 5l-5 -5z" className="fill-ui-text" />
        </Swatch>
        Double offered (diamond)
      </li>
      <li className="flex items-center gap-2">
        <Swatch>
          <line
            x1={12}
            x2={12}
            y1={1}
            y2={11}
            strokeWidth={2}
            className="stroke-ui-text"
          />
        </Swatch>
        Event shown (vertical line)
      </li>
    </ul>
  );
}
