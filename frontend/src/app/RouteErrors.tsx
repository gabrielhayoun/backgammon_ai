import { type ErrorComponentProps, Link, useRouter } from "@tanstack/react-router";

import { describeRoomError, describeWatchError } from "./room-errors";

const PANEL =
  "mx-4 grid justify-items-start gap-3 rounded-2xl border border-ui-border bg-ui-surface px-6 py-4 sm:mx-0";
const FOCUS =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";
const LINK = `rounded-md underline ${FOCUS}`;
const BUTTON = `rounded-md bg-ui-accent px-4 py-1.5 font-semibold text-ui-on-accent ${FOCUS}`;

/** Any address the app does not know. */
export function NotFound() {
  return (
    <section className={PANEL}>
      <h1 className="text-2xl font-bold">Page not found</h1>
      <p>There is nothing at this address.</p>
      <Link to="/play" className={LINK}>
        Start a new game
      </Link>
    </section>
  );
}

/** What the game room's route shows while its loader runs. */
export function GameRoomPending() {
  return (
    <p role="status" className={PANEL}>
      Loading the match…
    </p>
  );
}

/**
 * The game room's error page (TY732): why the room could not open, "Try again" when it
 * may help (it runs the loader again), and a way to a new game.
 */
export function GameRoomError({ error }: ErrorComponentProps) {
  const router = useRouter();
  const { title, text, retry } = describeRoomError(error);
  return (
    <section className={PANEL}>
      <h1 className="text-2xl font-bold">{title}</h1>
      <p>{text}</p>
      {retry ? (
        <button
          type="button"
          className={BUTTON}
          onClick={() => {
            void router.invalidate();
          }}
        >
          Try again
        </button>
      ) : null}
      <Link to="/play" className={LINK}>
        Start a new game
      </Link>
    </section>
  );
}

/**
 * The watch view's error page (TY732): why the match cannot be watched, "Try again" when
 * it may help, and a way back to the arena.
 */
export function WatchError({ error }: ErrorComponentProps) {
  const router = useRouter();
  const { title, text, retry } = describeWatchError(error);
  return (
    <section className={PANEL}>
      <h1 className="text-2xl font-bold">{title}</h1>
      <p>{text}</p>
      {retry ? (
        <button
          type="button"
          className={BUTTON}
          onClick={() => {
            void router.invalidate();
          }}
        >
          Try again
        </button>
      ) : null}
      <Link to="/arena" className={LINK}>
        Back to the arena
      </Link>
    </section>
  );
}
