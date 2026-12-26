import { getRouteApi, Link } from "@tanstack/react-router";

import { WatchRoom, type WatchLinks } from "../features/arena";
import { useBotCatalogue } from "../shared/match-setup";
import { LINK_CLASS } from "./links";

// The route's typed API, without importing the router (no circular import, TZ200).
const watchRoute = getRouteApi("/arena/$matchId");

// The watch view knows no routes: the app builds its links.
const LINKS: WatchLinks = {
  arena: (content) => (
    <Link to="/arena" className={LINK_CLASS}>
      {content}
    </Link>
  ),
  replay: (matchId, content) => (
    <Link to="/matches/$matchId/replay" params={{ matchId }} className={LINK_CLASS}>
      {content}
    </Link>
  ),
};

function reloadPage(): void {
  window.location.reload();
}

/** The watch view at `/arena/$matchId`, with its session from the route's loader. */
export function WatchRoute() {
  const { session, feel } = watchRoute.useLoaderData();
  // Which bot comments is the catalogue's to say (BG-69, spec Q004).
  const { catalogue } = useBotCatalogue();
  return (
    <WatchRoom
      key={session.matchId}
      session={session}
      feel={feel}
      bots={catalogue}
      onReload={reloadPage}
      links={LINKS}
    />
  );
}
