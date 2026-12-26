import { type KeyboardEvent, useId, useRef, useState } from "react";

import type { AppliedEvent } from "../game-session";
import type { CommentaryLine, CommentarySpeaker, Seats } from "../match";
import { CommentaryAnnouncer } from "./CommentaryAnnouncer";
import { CommentaryPanel } from "./CommentaryPanel";
import { describeEvent } from "./match-text";
import { PANEL } from "./styles";

/** Props of {@link MatchTabs}. */
export interface MatchTabsProps {
  /** The events applied since the page loaded or last resynchronised, oldest first. */
  readonly log: readonly AppliedEvent[];
  /** Who plays each side. */
  readonly seats: Seats;
  /** What the bots said, in event order. */
  readonly lines: readonly CommentaryLine[];
  /**
   * The seats held by bots, and how each talks: the Commentary tab exists when there is
   * one, so hot-seat has none.
   */
  readonly speakers: readonly CommentarySpeaker[];
  /** Whether new lines are announced in the live region: the guest's preference. */
  readonly announce: boolean;
}

type TabId = "moves" | "commentary";

interface Tab {
  readonly id: TabId;
  readonly label: string;
}

const MOVES: Tab = { id: "moves", label: "Moves" };
const COMMENTARY: Tab = { id: "commentary", label: "Commentary" };

const TAB =
  "border-b-2 px-1 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";

interface MovesPanelProps {
  readonly id: string;
  readonly labelledBy: string;
  readonly log: readonly AppliedEvent[];
}

function MovesPanel({ id, labelledBy, log }: MovesPanelProps) {
  return (
    <div
      id={id}
      role="tabpanel"
      aria-labelledby={labelledBy}
      // A panel without controls takes the focus, so the keyboard can scroll it (the
      // WAI-ARIA tabs pattern; axe's scrollable-region-focusable).
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
      tabIndex={0}
      className="max-h-64 overflow-y-auto rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus"
    >
      {log.length === 0 ? (
        <p className="text-ui-text-muted">No moves yet.</p>
      ) : (
        <ol className="grid list-decimal gap-0.5 pl-6">
          {log.map(({ seq, event }) => (
            <li key={seq}>{describeEvent(event)}</li>
          ))}
        </ol>
      )}
    </div>
  );
}

/**
 * The match's tabs (BG-27, BG-69), as the room, the history and the watch view show them:
 * **Moves**, the match's events newest last, and **Commentary**, what the bots said,
 * only when a seat is held by a bot. The tab list is built by hand, as it always was, to
 * the WAI-ARIA tabs pattern: one tab stop, the arrow keys, Home and End move between the
 * tabs and select them, and the selected tab labels its panel (spec Q001). A guest who
 * has not chosen sees Commentary first when a bot comments (Claude), and Moves
 * otherwise. The commentary's live region lives here, outside the panels, so that it
 * speaks whichever tab is shown.
 */
export function MatchTabs({ log, seats, lines, speakers, announce }: MatchTabsProps) {
  const id = useId();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const [chosen, setChosen] = useState<TabId | null>(null);
  const tabs: readonly Tab[] = speakers.length === 0 ? [MOVES] : [MOVES, COMMENTARY];
  const preferred: TabId = speakers.some((speaker) => speaker.talk === "comment")
    ? "commentary"
    : "moves";
  const wanted = chosen ?? preferred;
  const selected = tabs.find((tab) => tab.id === wanted) ?? MOVES;
  const panelId = `${id}-panel`;
  const tabId = (tab: Tab): string => `${id}-${tab.id}-tab`;

  function select(index: number): void {
    const tab = tabs[(index + tabs.length) % tabs.length];
    if (tab !== undefined) {
      setChosen(tab.id);
      refs.current[tabs.indexOf(tab)]?.focus();
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>): void {
    const at = tabs.indexOf(selected);
    const target = {
      ArrowRight: at + 1,
      ArrowLeft: at - 1,
      Home: 0,
      End: tabs.length - 1,
    }[event.key];
    if (target !== undefined) {
      event.preventDefault();
      select(target);
    }
  }

  return (
    <section className={PANEL}>
      {/* The keys of the tab list belong to the tabs inside it (the tabs pattern). */}
      {/* eslint-disable-next-line jsx-a11y/interactive-supports-focus */}
      <div
        role="tablist"
        aria-label="Match details"
        className="flex gap-3"
        onKeyDown={onKeyDown}
      >
        {tabs.map((tab, index) => (
          <button
            key={tab.id}
            ref={(element) => {
              refs.current[index] = element;
            }}
            id={tabId(tab)}
            type="button"
            role="tab"
            aria-selected={tab === selected}
            aria-controls={tab === selected ? panelId : undefined}
            tabIndex={tab === selected ? 0 : -1}
            className={`${TAB} ${tab === selected ? "border-ui-accent" : "border-transparent text-ui-text-muted"}`}
            onClick={() => {
              setChosen(tab.id);
            }}
          >
            {tab.label}
          </button>
        ))}
      </div>
      {selected === COMMENTARY ? (
        <CommentaryPanel
          id={panelId}
          labelledBy={tabId(COMMENTARY)}
          lines={lines}
          seats={seats}
          speakers={speakers}
        />
      ) : (
        <MovesPanel id={panelId} labelledBy={tabId(MOVES)} log={log} />
      )}
      <CommentaryAnnouncer
        lines={lines}
        seats={seats}
        enabled={announce && speakers.length > 0}
      />
    </section>
  );
}
