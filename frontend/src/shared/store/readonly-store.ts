import type { StoreApi } from "zustand/vanilla";

/**
 * A Zustand vanilla store as its readers see it (TY712): they read the state and
 * subscribe to it, with `useStore` in React, but only the service that owns the store
 * changes it, through its own methods.
 *
 * @typeParam T - The store's state.
 */
export type ReadonlyStore<T> = Pick<
  StoreApi<T>,
  "getState" | "getInitialState" | "subscribe"
>;
