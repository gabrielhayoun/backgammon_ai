import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import "./styles/global.css";
import { App } from "./app/App";

const rootElement = document.getElementById("root");

if (rootElement === null) {
  throw new Error("index.html has no #root element to mount the app into.");
}

createRoot(rootElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
