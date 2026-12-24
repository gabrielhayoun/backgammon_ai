import { getRouteApi, Link } from "@tanstack/react-router";

import { SettingsPage } from "../features/settings";

// The route's typed API, without importing the router (no circular import, TZ200).
const settingsRoute = getRouteApi("/settings");

const LINK =
  "justify-self-start rounded-md underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";

/** The settings page at `/settings`, with the link to the theme editor. */
export function SettingsRoute() {
  const { preferences } = settingsRoute.useRouteContext();
  return (
    <SettingsPage preferences={preferences}>
      <Link to="/settings/theme" className={LINK}>
        Design your own theme
      </Link>
    </SettingsPage>
  );
}
