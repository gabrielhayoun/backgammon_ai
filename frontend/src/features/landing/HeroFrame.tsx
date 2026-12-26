import { type ReactNode, useId } from "react";

/** Props of {@link HeroFrame}. */
export interface HeroFrameProps {
  /** The text alternative: it names the figure and is its caption. */
  readonly caption: string;
  /** The board. */
  readonly board: ReactNode;
  /** The control. */
  readonly controls: ReactNode;
}

/**
 * What the hero looks like, whatever it shows: a figure named by its caption, around the
 * board; the control below. The board sits in an `inert` wrapper: it is a picture of a
 * game that is not the visitor's, so its 27 buttons add no tab stop, and the caption is
 * its text alternative (spec BG-76, Q007). The caption is plain text: nothing is live.
 */
export function HeroFrame({ caption, board, controls }: HeroFrameProps) {
  const captionId = useId();
  return (
    <div className="mx-4 grid gap-3 rounded-2xl border border-ui-border bg-ui-surface px-4 py-4 sm:mx-0">
      <figure aria-labelledby={captionId} className="grid gap-3">
        <div inert>{board}</div>
        <figcaption id={captionId} className="text-sm text-ui-text-muted">
          {caption}
        </figcaption>
      </figure>
      {controls}
    </div>
  );
}
