import { getRouteApi, Link } from "@tanstack/react-router";

import { type ReplayLinks, ReplayPage } from "../features/replay";
import { LINK_CLASS } from "./links";

// The route's typed API, without importing the router (no circular import, TZ200).
const replayRoute = getRouteApi("/matches/$matchId/replay");

// The replay page knows no routes (spec Q007): the app builds its links.
const LINKS: ReplayLinks = {
  history: (content) => (
    <Link to="/history" className={LINK_CLASS}>
      {content}
    </Link>
  ),
  room: (matchId, content) => (
    <Link to="/matches/$matchId" params={{ matchId }} className={LINK_CLASS}>
      {content}
    </Link>
  ),
};

/**
 * The replay viewer at `/matches/$matchId/replay`. The event shown is the route's
 * `frame` search (spec Q002): moving the viewer replaces the URL's entry, so Back leaves
 * the replay instead of rewinding it, and a link opens the same moment.
 */
export function ReplayRoute() {
  const { matchId } = replayRoute.useParams();
  const { frame } = replayRoute.useSearch();
  const navigate = replayRoute.useNavigate();
  return (
    <ReplayPage
      matchId={matchId}
      frame={frame ?? null}
      onFrameChange={(next) => {
        void navigate({ search: { frame: next }, replace: true });
      }}
      links={LINKS}
    />
  );
}
