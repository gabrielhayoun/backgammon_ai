import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

import { installMatchMediaShim, resetMatchMediaShim } from "./match-media";

// jsdom has no matchMedia; the shim stands in for it in every test (TY741).
installMatchMediaShim();

// Vitest globals are off, so Testing Library cannot register its own cleanup.
afterEach(() => {
  cleanup();
  resetMatchMediaShim();
});
