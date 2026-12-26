import { getRouteApi, Link } from "@tanstack/react-router";

import { GameRoom } from "../features/game";
import { useBotCatalogue } from "../shared/match-setup";

// The route's typed API, without importing the router (no circular import, TZ200).
const gameRoomRoute = getRouteApi("/matches/$matchId");

const LINK =
  "rounded-md underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";

function reloadPage(): void {
  window.location.reload();
}

/** The game room at `/matches/$matchId`, with its session from the route's loader. */
export function GameRoomRoute() {
  const { me, session, feel } = gameRoomRoute.useLoaderData();
  // Which bot comments is the catalogue's to say (BG-69, spec Q004).
  const { catalogue } = useBotCatalogue();
  return (
    <GameRoom
      key={session.matchId}
      session={session}
      feel={feel}
      me={me}
      bots={catalogue}
      onReload={reloadPage}
    >
      <span className="flex flex-wrap gap-x-4 gap-y-1 justify-self-start">
        <Link to="/play" className={LINK}>
          New game
        </Link>
        <Link
          to="/matches/$matchId/replay"
          params={{ matchId: session.matchId }}
          className={LINK}
        >
          Replay this match
        </Link>
      </span>
    </GameRoom>
  );
}
