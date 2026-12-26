import { Link } from "@tanstack/react-router";

import { type HistoryLinks, HistoryPage } from "../features/history";
import { LINK_CLASS } from "./links";

// The history page knows no routes (spec Q007): the app builds its links.
const LINKS: HistoryLinks = {
  replay: ({ matchId, label }, content) => (
    <Link
      to="/matches/$matchId/replay"
      params={{ matchId }}
      aria-label={label}
      className={LINK_CLASS}
    >
      {content}
    </Link>
  ),
  room: ({ matchId, label }, content) => (
    <Link
      to="/matches/$matchId"
      params={{ matchId }}
      aria-label={label}
      className={LINK_CLASS}
    >
      {content}
    </Link>
  ),
  play: (content) => (
    <Link to="/play" className={LINK_CLASS}>
      {content}
    </Link>
  ),
};

/** The history page at `/history`. */
export function HistoryRoute() {
  return <HistoryPage links={LINKS} />;
}
