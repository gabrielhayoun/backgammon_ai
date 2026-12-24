import { useEffect } from "react";

/**
 * Unlocks the page's audio on the first press or key while the component is mounted
 * (TY714: a subscription to the browser): browsers start audio suspended until the page
 * is used, so the sounds of the opponent's moves would otherwise stay silent.
 *
 * @param sounds - What to unlock, such as the page's `SoundBoard`.
 */
export function useAudioUnlock(sounds: { unlock(): void }): void {
  useEffect(() => {
    const events = ["pointerdown", "keydown"] as const;
    const unlock = () => {
      sounds.unlock();
      stop();
    };
    const stop = () => {
      for (const type of events) {
        document.removeEventListener(type, unlock);
      }
    };
    for (const type of events) {
      document.addEventListener(type, unlock);
    }
    return stop;
  }, [sounds]);
}
