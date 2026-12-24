import { getRouteApi, useLocation } from "@tanstack/react-router";

import { themeFromHash } from "../domain/theme";
import { ThemeEditorPage } from "../features/settings";

// The route's typed API, without importing the router (no circular import, TZ200).
const themeEditorRoute = getRouteApi("/settings/theme");

const EDITOR_PATH = "/settings/theme";

/**
 * The theme editor at `/settings/theme`. A theme shared as a link arrives in the
 * address's fragment, `#theme=v1.…`, which no server receives: the route reads it with
 * `themeFromHash`, and keys the page by it, so opening another link starts afresh.
 */
export function ThemeEditorRoute() {
  const { preferences } = themeEditorRoute.useRouteContext();
  const hash = useLocation({ select: (location) => location.hash });
  return (
    <ThemeEditorPage
      key={hash}
      preferences={preferences}
      shareBase={`${window.location.origin}${EDITOR_PATH}`}
      imported={themeFromHash(hash)}
    />
  );
}
