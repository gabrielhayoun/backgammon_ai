import { OUTLINED_BUTTON } from "../../shared/match-ui";

/** Props of {@link HeroControls}. */
export interface HeroControlsProps {
  /** Whether the replay is advancing by itself. */
  readonly playing: boolean;
  /** Whether there is nothing to play yet: the recording has not loaded. */
  readonly disabled: boolean;
  readonly onToggle: () => void;
}

const ICON = "size-4 shrink-0 fill-current";

/**
 * The hero's one control (WCAG 2.2.2): a native button, visible, that pauses the replay
 * and plays it again, reachable and pressable with the keyboard. Its name says what it
 * does now, and the same words are on it, so voice control and screen readers agree. It
 * is a button, not a switch: its name changes, so it holds no pressed state.
 */
export function HeroControls({ playing, disabled, onToggle }: HeroControlsProps) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onToggle}
      className={`inline-flex items-center gap-2 justify-self-start ${OUTLINED_BUTTON}`}
    >
      <svg viewBox="0 0 16 16" aria-hidden="true" className={ICON}>
        {playing ? (
          <path d="M3 2h3.5v12H3zM9.5 2H13v12H9.5z" />
        ) : (
          <path d="M4 2l10 6-10 6z" />
        )}
      </svg>
      {playing ? "Pause the replay" : "Play the replay"}
    </button>
  );
}
