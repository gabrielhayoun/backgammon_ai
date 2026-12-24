// The dev playground's entry (BG-17). Only `dev/playground.html` loads it, and only the dev
// server serves that page: `vite build` builds `index.html` alone, and the dev-only
// guard fails the build if this code ever reaches the bundle.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import "../../styles/global.css";
import { Playground } from "./Playground";
import { parsePlaygroundSelection } from "./playground-selection";

const rootElement = document.getElementById("root");

if (rootElement === null) {
  throw new Error(
    "dev/playground.html has no #root element to mount the playground into.",
  );
}

// The URL is the playground's only state: it is read once, and the page's form loads a
// new URL to change it.
createRoot(rootElement).render(
  <StrictMode>
    <Playground selection={parsePlaygroundSelection(window.location.search)} />
  </StrictMode>,
);
