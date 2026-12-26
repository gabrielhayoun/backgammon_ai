import { Link } from "@tanstack/react-router";

import { LeaderboardPage } from "../features/bots";
import { LINK_CLASS } from "./links";

/** The leaderboard at `/leaderboard`. */
export function LeaderboardRoute() {
  return (
    <LeaderboardPage
      arenaLink={(content) => (
        <Link to="/arena" className={LINK_CLASS}>
          {content}
        </Link>
      )}
    />
  );
}
