import type { ConnectionStatus } from "../../shared/ws";
import { connectionText } from "./game-room-text";
import { BUTTON } from "../../shared/match-ui";

/** Props of {@link ConnectionBanner}. */
export interface ConnectionBannerProps {
  readonly status: ConnectionStatus;
  /** Reloads the page, for a client the server no longer speaks to (4426, 1009). */
  readonly onReload: () => void;
}

/**
 * Where the match's connection stands, in a polite live region; when the server refused
 * it for good, an alert that says why, with a reload button when reloading helps.
 */
export function ConnectionBanner({ status, onReload }: ConnectionBannerProps) {
  const text = connectionText(status);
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
