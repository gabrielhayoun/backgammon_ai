import { getRouteApi, Link } from "@tanstack/react-router";
import { useState } from "react";

import {
  type HeroFeel,
  LandingPage,
  type LandingLinks,
  loadRecording,
} from "../features/landing";
import { speedFactor } from "../shared/preferences";

// The route's typed API, without importing the router (no circular import, TZ200).
const landingRoute = getRouteApi("/");

// The landing page knows no routes: the app builds its links, in the classes it gives.
const LINKS: LandingLinks = {
  play: (className, content) => (
    <Link to="/play" className={className}>
      {content}
    </Link>
  ),
  arena: (className, content) => (
    <Link to="/arena" className={className}>
      {content}
    </Link>
  ),
  leaderboard: (className, content) => (
    <Link to="/leaderboard" className={className}>
      {content}
    </Link>
  ),
};

/**
 * The landing page at `/`. The hero's animation queue is the game room's, built by the
 * app's context without its sounds; its clock is the one the queue's steps wait on. The
 * route has no loader and calls no server, so it opens at once, API or no API.
 */
export function LandingRoute() {
  const { animate, scheduler, preferences, reducedMotion } =
    landingRoute.useRouteContext();
  const [feel] = useState<HeroFeel>(() => ({
    animate: (session) => animate(session, null, { silent: true }),
    scheduler,
    speed: () => speedFactor(preferences.store.getState().speed),
    reducedMotion,
  }));
  return <LandingPage links={LINKS} feel={feel} load={loadRecording} />;
}
