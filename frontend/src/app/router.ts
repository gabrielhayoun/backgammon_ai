/**
 * The routes (BG-26, BG-42, BG-45), code-based: the play page at `/`, the game room at
 * `/matches/$matchId`, the history at `/history`, a match's replay at
 * `/matches/$matchId/replay`, the settings at `/settings`, the theme editor at
 * `/settings/theme`, and "Page not found" for the rest. The router's context carries the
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
import { loadGameRoom } from "./game-room-loader";
import { GameRoomRoute } from "./GameRoomRoute";
import { HistoryRoute } from "./HistoryRoute";
import { PlayRoute } from "./PlayRoute";
import { parseReplaySearch } from "./replay-search";
import { ReplayRoute } from "./ReplayRoute";
import { parseMatchIdParam } from "./room-errors";
import { RootLayout } from "./RootLayout";
import { GameRoomError, GameRoomPending, NotFound } from "./RouteErrors";
import { SettingsRoute } from "./SettingsRoute";
import { ThemeEditorRoute } from "./ThemeEditorRoute";

const rootRoute = createRootRouteWithContext<AppContext>()({
  component: RootLayout,
  notFoundComponent: NotFound,
});

const playRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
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
  playRoute,
  gameRoomRoute,
  historyRoute,
  replayRoute,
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
