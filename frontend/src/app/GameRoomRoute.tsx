import { getRouteApi, Link } from "@tanstack/react-router";

import { GameRoom } from "../features/game";

// The route's typed API, without importing the router (no circular import, TZ200).
const gameRoomRoute = getRouteApi("/matches/$matchId");

const LINK =
  "justify-self-start rounded-md underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";

function reloadPage(): void {
  window.location.reload();
}

/** The game room at `/matches/$matchId`, with its session from the route's loader. */
export function GameRoomRoute() {
  const { me, session, feel } = gameRoomRoute.useLoaderData();
  return (
    <GameRoom
      key={session.matchId}
      session={session}
      feel={feel}
      me={me}
      onReload={reloadPage}
    >
      <Link to="/" className={LINK}>
        New game
      </Link>
    </GameRoom>
  );
}
