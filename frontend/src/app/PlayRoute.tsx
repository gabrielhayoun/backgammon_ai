import { getRouteApi, useNavigate } from "@tanstack/react-router";

import { PlayPage } from "../features/play";

// The route's typed API, without importing the router (no circular import, TZ200).
const playRoute = getRouteApi("/play");

/** The play page at `/play`: once a match starts, its room opens. */
export function PlayRoute() {
  const navigate = useNavigate();
  const { preferences } = playRoute.useRouteContext();
  return (
    <PlayPage
      preferences={preferences}
      onStarted={(matchId) => {
        void navigate({ to: "/matches/$matchId", params: { matchId } });
      }}
    />
  );
}
