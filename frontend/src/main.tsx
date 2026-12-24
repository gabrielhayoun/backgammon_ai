import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import "./styles/global.css";
import { App } from "./app/App";
import { browserPlatform, createAppContext } from "./app/app-context";
import { createAppRouter } from "./app/router";

const rootElement = document.getElementById("root");

if (rootElement === null) {
  throw new Error("index.html has no #root element to mount the app into.");
}

// The page's services and router are built once, outside React (TZ421).
const context = createAppContext(browserPlatform());
const router = createAppRouter(context);

createRoot(rootElement).render(
  <StrictMode>
    <App context={context} router={router} />
  </StrictMode>,
);
