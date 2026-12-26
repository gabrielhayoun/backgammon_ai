/**
 * The routes (BG-26, BG-42, BG-45, BG-71, BG-76, BG-77), code-based: the landing page at `/`, the
 * play page at `/play`, the game room at `/matches/$matchId`, the history at `/history`, a match's replay at
 * `/matches/$matchId/replay`, the arena at `/arena` and its watch view at
 * `/arena/$matchId`, the leaderboard at `/leaderboard`, the settings at `/settings`, the
 * theme editor at `/settings/theme`, and "Page not found" for the rest. The router's context carries the
 * page's services to the loaders and the routes; the dev playground is a page of its own
 * and is not routed here.
 *
 * Only the landing page, the frame and the error pages are in the first script (BG-77):
 * every other page, with its loader, is a chunk that the router fetches when its link is
 * hovered, focused or followed, so a visitor downloads what the page they open needs. The
 * loaders of the pages that read the server start their request at once, in parallel
 * with the page's chunk, and never wait for it: the page draws its own loading state.
 *
 * @packageDocumentation
 */

import {
  createRootRouteWithContext,
  createRoute,
  createRouter,
  lazyRouteComponent,
  type RouterHistory,
} from "@tanstack/react-router";

import { botCatalogueOptions, replayQueryOptions } from "../shared/api";
import type { AppContext } from "./app-context";
import { LandingRoute } from "./LandingRoute";
import { parseReplaySearch } from "./replay-search";
import { parseMatchIdParam } from "./room-errors";
import { RootLayout } from "./RootLayout";
import { GameRoomError, GameRoomPending, NotFound, WatchError } from "./RouteErrors";

/**
 * Starts a request that the page will read, and lets go of it: its failure is not a
 * route's to show, the page asks again and shows its own loading and error states.
 *
 * @param request - The request, already started.
 */
function startEarly(request: Promise<unknown>): void {
  void request.catch(() => undefined);
}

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
  loader: ({ context }) => {
    startEarly(context.queryClient.query(botCatalogueOptions(context.api)));
  },
  component: lazyRouteComponent(() => import("./PlayRoute"), "PlayRoute"),
});

const gameRoomRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/matches/$matchId",
  params: {
    parse: ({ matchId }) => ({ matchId: parseMatchIdParam(matchId) }),
    stringify: ({ matchId }) => ({ matchId }),
  },
  // Its loader opens a session on the match: following the link does that, hovering does not.
  preload: false,
  loader: async ({ context, params }) => {
    const { loadGameRoom } = await import("./game-room-loader");
    return loadGameRoom(context, params.matchId);
  },
  component: lazyRouteComponent(() => import("./GameRoomRoute"), "GameRoomRoute"),
  pendingComponent: GameRoomPending,
  errorComponent: GameRoomError,
});

const historyRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/history",
  component: lazyRouteComponent(() => import("./HistoryRoute"), "HistoryRoute"),
});

// The replay reads its data in the page (TanStack Query); its loader only starts the same
// request early. A malformed match id lands on the room's error page, which says "No such
// match".
const replayRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/matches/$matchId/replay",
  params: {
    parse: ({ matchId }) => ({ matchId: parseMatchIdParam(matchId) }),
    stringify: ({ matchId }) => ({ matchId }),
  },
  validateSearch: parseReplaySearch,
  loader: ({ context, params }) => {
    startEarly(
      context.queryClient.query(
        replayQueryOptions(context.queryClient, context.api, params.matchId),
      ),
    );
  },
  component: lazyRouteComponent(() => import("./ReplayRoute"), "ReplayRoute"),
  errorComponent: GameRoomError,
});

const arenaRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/arena",
  loader: ({ context }) => {
    startEarly(context.queryClient.query(botCatalogueOptions(context.api)));
  },
  component: lazyRouteComponent(() => import("./ArenaRoute"), "ArenaRoute"),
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
  preload: false,
  loader: async ({ context, params }) => {
    const { loadWatch } = await import("./watch-loader");
    return loadWatch(context, params.matchId);
  },
  component: lazyRouteComponent(() => import("./WatchRoute"), "WatchRoute"),
  pendingComponent: GameRoomPending,
  errorComponent: WatchError,
});

const leaderboardRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/leaderboard",
  loader: ({ context }) => {
    startEarly(context.queryClient.query(botCatalogueOptions(context.api)));
  },
  component: lazyRouteComponent(() => import("./LeaderboardRoute"), "LeaderboardRoute"),
});

const settingsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/settings",
  component: lazyRouteComponent(() => import("./SettingsRoute"), "SettingsRoute"),
});

const themeEditorRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/settings/theme",
  component: lazyRouteComponent(() => import("./ThemeEditorRoute"), "ThemeEditorRoute"),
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
    // A link's page is fetched when the pointer or the focus reaches it (BG-77).
    defaultPreload: "intent",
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
