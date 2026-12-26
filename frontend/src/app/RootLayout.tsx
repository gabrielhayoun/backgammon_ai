import { Link, Outlet } from "@tanstack/react-router";

import { LINK_CLASS } from "./links";

/**
 * The frame of every page: a top bar with the link home and the links to the play page, the
 * arena, the leaderboard, the history and the settings, and the page. Text always sits on the theme's surface, never on the
 * page's background, which may be a texture. No side padding on phones: a 390 px wide
 * board keeps its points 24 px wide.
 */
export function RootLayout() {
  return (
    <div className="mx-auto grid w-full max-w-4xl content-start gap-4 py-4 sm:px-6">
      <header className="mx-4 flex flex-wrap items-center justify-between gap-x-6 rounded-2xl border border-ui-border bg-ui-surface px-6 py-2 sm:mx-0">
        <Link
          to="/"
          className="rounded-md text-lg font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus"
        >
          Backgammon AI
        </Link>
        <nav aria-label="Main" className="flex flex-wrap gap-x-4 gap-y-1">
          <Link to="/play" className={LINK_CLASS}>
            Play
          </Link>
          <Link to="/arena" className={LINK_CLASS}>
            Arena
          </Link>
          <Link to="/leaderboard" className={LINK_CLASS}>
            Leaderboard
          </Link>
          <Link to="/history" className={LINK_CLASS}>
            History
          </Link>
          <Link to="/settings" className={LINK_CLASS}>
            Settings
          </Link>
        </nav>
      </header>
      <main className="grid gap-4">
        <Outlet />
      </main>
    </div>
  );
}
