/**
 * The routes (BG-26, BG-42, BG-45, BG-71, BG-76), code-based: the landing page at `/`, the
 * play page at `/play`, the game room at `/matches/$matchId`, the history at `/history`, a match's replay at
 * `/matches/$matchId/replay`, the arena at `/arena` and its watch view at
 * `/arena/$matchId`, the leaderboard at `/leaderboard`, the settings at `/settings`, the
 * theme editor at `/settings/theme`, and "Page not found" for the rest. The router's context carries the
 * page's services to the loaders and the routes; the dev playground is a page of its own
 * and is not routed here.
 *
 * @packageDocumentation
 */

import {
  createRootRouteWithContext,
  createRoute,
  createRouter,
  type RouterHistory,
} from "@tanstack/react-router";

import type { AppContext } from "./app-context";
import { ArenaRoute } from "./ArenaRoute";
import { loadGameRoom } from "./game-room-loader";
import { GameRoomRoute } from "./GameRoomRoute";
import { HistoryRoute } from "./HistoryRoute";
import { LandingRoute } from "./LandingRoute";
import { LeaderboardRoute } from "./LeaderboardRoute";
import { PlayRoute } from "./PlayRoute";
import { parseReplaySearch } from "./replay-search";
import { ReplayRoute } from "./ReplayRoute";
import { parseMatchIdParam } from "./room-errors";
import { RootLayout } from "./RootLayout";
import { GameRoomError, GameRoomPending, NotFound, WatchError } from "./RouteErrors";
import { SettingsRoute } from "./SettingsRoute";
import { ThemeEditorRoute } from "./ThemeEditorRoute";
import { loadWatch } from "./watch-loader";
import { WatchRoute } from "./WatchRoute";

const rootRoute = createRootRouteWithContext<AppContext>()({
  component: RootLayout,
  notFoundComponent: NotFound,
});

const landingRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  component: LandingRoute,
});

const playRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/play",
  component: PlayRoute,
});

const gameRoomRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/matches/$matchId",
  params: {
    parse: ({ matchId }) => ({ matchId: parseMatchIdParam(matchId) }),
    stringify: ({ matchId }) => ({ matchId }),
  },
  loader: ({ context, params }) => loadGameRoom(context, params.matchId),
  component: GameRoomRoute,
  pendingComponent: GameRoomPending,
  errorComponent: GameRoomError,
});

const historyRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/history",
  component: HistoryRoute,
});

// The replay reads its data in the page (TanStack Query), so there is no loader; a
// malformed match id lands on the room's error page, which says "No such match".
const replayRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/matches/$matchId/replay",
  params: {
    parse: ({ matchId }) => ({ matchId: parseMatchIdParam(matchId) }),
    stringify: ({ matchId }) => ({ matchId }),
  },
  validateSearch: parseReplaySearch,
  component: ReplayRoute,
  errorComponent: GameRoomError,
});

const arenaRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/arena",
  component: ArenaRoute,
});

// A watched match is an exhibition: the loader opens a watcher's session on it, or sends
// a finished one to its replay. Anything else is refused with FORBIDDEN, said plainly.
const watchRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/arena/$matchId",
  params: {
    parse: ({ matchId }) => ({ matchId: parseMatchIdParam(matchId) }),
    stringify: ({ matchId }) => ({ matchId }),
  },
  loader: ({ context, params }) => loadWatch(context, params.matchId),
  component: WatchRoute,
  pendingComponent: GameRoomPending,
  errorComponent: WatchError,
});

const leaderboardRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/leaderboard",
  component: LeaderboardRoute,
});

const settingsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/settings",
  component: SettingsRoute,
});

const themeEditorRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/settings/theme",
  component: ThemeEditorRoute,
});

const routeTree = rootRoute.addChildren([
  landingRoute,
  playRoute,
  gameRoomRoute,
  historyRoute,
  replayRoute,
  arenaRoute,
  watchRoute,
  leaderboardRoute,
  settingsRoute,
  themeEditorRoute,
]);

/**
 * Creates the app's router.
 *
 * @param context - The page's services, for the loaders.
 * @param history - The history to use; the browser's when left out (tests pass a memory
 *   history).
 * @returns The router.
 */
export function createAppRouter(context: AppContext, history?: RouterHistory) {
  return createRouter({
    routeTree,
    context,
    ...(history === undefined ? {} : { history }),
  });
}

/** The app's router type, registered so that links and route APIs are typed. */
export type AppRouter = ReturnType<typeof createAppRouter>;

declare module "@tanstack/react-router" {
  interface Register {
    router: AppRouter;
  }
}
