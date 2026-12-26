import type { ConnectionStatus } from "../../shared/ws";
import { BUTTON } from "../../shared/match-ui";
import { watchConnectionText } from "./arena-text";

/** Props of {@link WatchConnection}. */
export interface WatchConnectionProps {
  readonly status: ConnectionStatus;
  /** Reloads the page, for a client the server no longer speaks to (4426, 1009). */
  readonly onReload: () => void;
}

/**
 * Where the watcher's connection stands, in a polite live region; when the server
 * stopped it for good (a match that cannot be watched, no such match, too many watchers),
 * an alert that says why, with a reload button when reloading helps.
 */
export function WatchConnection({ status, onReload }: WatchConnectionProps) {
  const text = watchConnectionText(status);
  if (status.kind !== "refused") {
    return (
      <p role="status" aria-label="Connection" className="text-ui-text-muted">
        {text}
      </p>
    );
  }
  const reload = status.reason === "outdated" || status.reason === "frame-too-large";
  return (
    <div
      role="alert"
      className="grid justify-items-start gap-2 rounded-xl border border-ui-accent bg-ui-surface px-4 py-3"
    >
      <p className="font-semibold">{text}</p>
      {reload ? (
        <button type="button" className={BUTTON} onClick={onReload}>
          Reload the page
        </button>
      ) : null}
    </div>
  );
}
