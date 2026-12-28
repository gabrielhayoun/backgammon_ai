// The clip board's entry (BG-89). Only `dev/clip.html` loads it, and only the dev server
// serves that page: `vite build` builds `index.html` alone, and the dev-only guard fails
// the build if this code ever reaches the bundle.
import { StrictMode } from "react";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";

import "../../styles/global.css";
import "./clip-api";
import { ClipBoard } from "./ClipBoard";
import { parseClipFrame, parseClipSettings } from "./clip-frame";

const rootElement = document.getElementById("root");

if (rootElement === null) {
  throw new Error("dev/clip.html has no #root element to mount the board into.");
}

const root = createRoot(rootElement);
const settings = parseClipSettings(window.location.search);

// The spec draws one frame after another: each call renders at once, so that the next
// screenshot never catches the board half way.
window.showClipFrame = (frame: unknown) => {
  flushSync(() => {
    root.render(
      <StrictMode>
        <ClipBoard settings={settings} frame={parseClipFrame(frame)} />
      </StrictMode>,
    );
  });
};
