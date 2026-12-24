/**
 * The routes (BG-26), code-based: the play page at `/`, the game room at
 * `/matches/$matchId`, and "Page not found" for the rest. The router's context carries
 * the page's services to the loaders; the dev playground is a page of its own and is
 * not routed here.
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
import { PlayRoute } from "./PlayRoute";
import { parseMatchIdParam } from "./room-errors";
import { RootLayout } from "./RootLayout";
import { GameRoomError, GameRoomPending, NotFound } from "./RouteErrors";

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

const routeTree = rootRoute.addChildren([playRoute, gameRoomRoute]);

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
