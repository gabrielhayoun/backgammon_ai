import type { CommentaryLine, Seats } from "../match";
import { authorText, KIND_NAMES } from "./commentary-text";

/** Props of {@link CommentaryLineItem}. */
export interface CommentaryLineItemProps {
  readonly line: CommentaryLine;
  /** Who plays each side: the bot's name comes from the seat of the line's side. */
  readonly seats: Seats;
}

/**
 * One line a bot said (BG-69): who said it (the bot's name and its colour), its kind and
 * its text, which wraps wherever it must. The text is a React text node: markup in it
 * is shown as the characters it is, never parsed (TZ103). A notice is set off by the
 * accent colour.
 */
export function CommentaryLineItem({ line, seats }: CommentaryLineItemProps) {
  return (
    <li
      className={`grid gap-0.5 border-l-4 pl-3 ${line.kind === "notice" ? "border-ui-accent" : "border-ui-border"}`}
    >
      <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-sm">
        <span className="font-semibold">{authorText(seats, line.side)}</span>
        <span className="rounded-full border border-ui-border px-2 text-ui-text-muted">
          {KIND_NAMES[line.kind]}
        </span>
      </p>
      <p className="[overflow-wrap:anywhere]">{line.text}</p>
    </li>
  );
}
