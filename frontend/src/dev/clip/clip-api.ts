// The two functions that the clip's Playwright spec calls on the page (BG-89): `main.tsx`
// installs them, and the spec waits for `showClipFrame` before it draws the first frame.
declare global {
  interface Window {
    /** Draws a frame of the clip's data on the board, and returns once it is on screen. */
    showClipFrame?: (frame: unknown) => void;
  }
}

export {};
