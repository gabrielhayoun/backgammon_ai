import { Link, useNavigate } from "@tanstack/react-router";

import { type ArenaLinks, ArenaPage } from "../features/arena";
import { LINK_CLASS } from "./links";

// The arena page knows no routes: the app builds its links.
const LINKS: ArenaLinks = {
  watch: ({ matchId, label }, content) => (
    <Link
      to="/arena/$matchId"
      params={{ matchId }}
      aria-label={label}
      className={LINK_CLASS}
    >
      {content}
    </Link>
  ),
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
};

/** The arena page at `/arena`: once a match starts, its watch view opens. */
export function ArenaRoute() {
  const navigate = useNavigate();
  return (
    <ArenaPage
      links={LINKS}
      onStarted={(matchId) => {
        void navigate({ to: "/arena/$matchId", params: { matchId } });
      }}
    />
  );
}
