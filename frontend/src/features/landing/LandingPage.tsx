import { type ReactNode, useId } from "react";

import { BUTTON, OUTLINED_BUTTON, PANEL } from "../../shared/match-ui";
import { type HeroFeel } from "./HeroPlayer";
import { HeroFigure } from "./HeroFigure";
import {
  DOCS_URL,
  LANDING_STATEMENT,
  LANDING_TITLE,
  REPOSITORY_URL,
} from "./landing-text";
import type { LoadRecording } from "./load-recording";

/**
 * The links the landing page asks the app for: it knows no routes. Each builds a link
 * with the classes the page gives it, so that it looks like the button it is.
 */
export interface LandingLinks {
  /** To the new-game page. */
  readonly play: (className: string, content: ReactNode) => ReactNode;
  /** To the arena. */
  readonly arena: (className: string, content: ReactNode) => ReactNode;
  /** To the leaderboard. */
  readonly leaderboard: (className: string, content: ReactNode) => ReactNode;
}

/** Props of {@link LandingPage}. */
export interface LandingPageProps {
  readonly links: LandingLinks;
  /** What the hero needs from the app: the animation queue and the time. */
  readonly feel: HeroFeel;
  /** Where the hero's recording comes from. */
  readonly load: LoadRecording;
}

const CTA = "text-center";
const EXTERNAL =
  "rounded-md underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";

/**
 * The landing page (BG-76, FR-411, US-31): what the project is, three ways in (play a
 * bot, watch the arena, see the leaderboard), the links to the documentation and the
 * repository, and, as the hero, the board replaying a recorded match between two bots.
 * Everything but the hero is there at the first paint, and nothing on the page calls the
 * server: the ways in are links, and the pages they open say what failed when the API is
 * down.
 */
export function LandingPage({ links, feel, load }: LandingPageProps) {
  const headingId = useId();
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)] lg:items-start">
      <section aria-labelledby={headingId} className={`${PANEL} content-start gap-3`}>
        <h1
          id={headingId}
          className="text-[length:clamp(1.75rem,4vw,2.1rem)] leading-tight font-bold"
        >
          {LANDING_TITLE}
        </h1>
        {LANDING_STATEMENT.map((paragraph) => (
          <p key={paragraph} className="text-ui-text-muted">
            {paragraph}
          </p>
        ))}
        <div className="grid gap-2">
          {links.play(`${BUTTON} ${CTA}`, "Play a bot")}
          {links.arena(`${OUTLINED_BUTTON} ${CTA}`, "Watch the arena")}
          {links.leaderboard(`${OUTLINED_BUTTON} ${CTA}`, "See the leaderboard")}
        </div>
        <p className="flex flex-wrap gap-x-4 gap-y-1">
          <a href={DOCS_URL} className={EXTERNAL}>
            Documentation
          </a>
          <a href={REPOSITORY_URL} className={EXTERNAL}>
            Source code on GitHub
          </a>
        </p>
      </section>
      <HeroFigure feel={feel} load={load} />
    </div>
  );
}
