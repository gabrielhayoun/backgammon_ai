import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

import { installMatchMediaShim, resetMatchMediaShim } from "./match-media";

// jsdom has no matchMedia; the shim stands in for it in every test (TY741).
installMatchMediaShim();

// jsdom does not implement scrolling, and TanStack Router scrolls to the top after each
// navigation: a platform shim, so the router's calls do nothing instead of logging.
Object.defineProperty(window, "scrollTo", {
  configurable: true,
  writable: true,
  value: () => undefined,
});

// jsdom does not implement pointer capture, which the board's drags use (BG-27): a
// platform shim, so capturing a pointer does nothing instead of throwing.
for (const method of ["setPointerCapture", "releasePointerCapture"] as const) {
  Object.defineProperty(Element.prototype, method, {
    configurable: true,
    writable: true,
    value: () => undefined,
  });
}

// Vitest globals are off, so Testing Library cannot register its own cleanup.
afterEach(() => {
  cleanup();
  resetMatchMediaShim();
});
