import { useEffect, useRef } from "react";

import { type Destination, formatRoute } from "../../domain/move";
import { placeName, routeText } from "./move-input-text";
import { OUTLINED_BUTTON, PANEL } from "../../shared/match-ui";

/** Props of {@link MoveChoice}. */
export interface MoveChoiceProps {
  /** Where the checker comes from, in the mover's numbering. */
  readonly source: number;
  /** The destination whose routes end differently. */
  readonly destination: Destination;
  readonly onChoose: (index: number) => void;
  readonly onCancel: () => void;
}

/**
 * Asks which way to go when one destination can be reached in ways that end differently
 * (a hit on the way, another die): one button per route, and Cancel (BG-27, spec Q003).
 * The first route takes the focus, which goes back where it was when the choice closes.
 */
export function MoveChoice({
  source,
  destination,
  onChoose,
  onCancel,
}: MoveChoiceProps) {
  const first = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const previous = document.activeElement;
    first.current?.focus();
    return () => {
      if (previous instanceof HTMLElement && previous.isConnected) {
        previous.focus();
      }
    };
  }, []);
  const label = `Choose how to move from ${placeName(source)} to ${placeName(destination.to)}`;
  return (
    <div role="group" aria-label={label} className={PANEL}>
      <p className="font-semibold">{`${label}:`}</p>
      <div className="flex flex-wrap gap-2">
        {destination.routes.map((route, index) => (
          <button
            key={`${formatRoute(route.edges)} ${String(route.end)}`}
            ref={index === 0 ? first : undefined}
            type="button"
            className={OUTLINED_BUTTON}
            onClick={() => {
              onChoose(index);
            }}
          >
            {routeText(route)}
          </button>
        ))}
        <button type="button" className={OUTLINED_BUTTON} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </div>
  );
}
