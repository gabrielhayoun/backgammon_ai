import { useNavigate } from "@tanstack/react-router";

import { PlayPage } from "../features/play";

/** The play page at `/`: once a match starts, its room opens. */
export function PlayRoute() {
  const navigate = useNavigate();
  return (
    <PlayPage
      onStarted={(matchId) => {
        void navigate({ to: "/matches/$matchId", params: { matchId } });
      }}
    />
  );
}
