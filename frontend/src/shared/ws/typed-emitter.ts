/** A listener of one type of event. */
export type Listener<T> = (payload: T) => void;

/** What {@link TypedEmitter.on} accepts besides the listener. */
export interface ListenerOptions {
  /** Removes the listener when it aborts; a listener is not added if it already has. */
  readonly signal?: AbortSignal;
}

type ListenerSets<Events> = { [K in keyof Events]?: Set<Listener<Events[K]>> };

/**
 * Typed events instead of strings (TY503): `Events` maps each event's name to its
 * payload, so a misspelt name or a wrong payload fails to compile. Listeners run in the
 * order they were added, and an emit works on a copy of the list, so a listener may
 * remove itself or another while it runs.
 *
 * @typeParam Events - The event map, such as `{ opened: { reconnect: boolean } }`.
 */
export class TypedEmitter<Events extends object> {
  readonly #listeners: ListenerSets<Events> = {};

  /**
   * Adds a listener.
   *
   * @param type - The event's name.
   * @param listener - Called with each payload of that event.
   * @param options - An optional signal that removes the listener when it aborts.
   * @returns A function that removes the listener.
   */
  on<K extends keyof Events>(
    type: K,
    listener: Listener<Events[K]>,
    options: ListenerOptions = {},
  ): () => void {
    const { signal } = options;
    const listeners = this.#listeners[type] ?? new Set<Listener<Events[K]>>();
    const off = (): void => {
      listeners.delete(listener);
    };
    if (signal?.aborted === true) {
      return off;
    }
    this.#listeners[type] = listeners;
    listeners.add(listener);
    signal?.addEventListener("abort", off, { once: true });
    return off;
  }

  /**
   * Calls every listener of an event with its payload.
   *
   * @param type - The event's name.
   * @param payload - What the listeners receive.
   */
  emit<K extends keyof Events>(type: K, payload: Events[K]): void {
    for (const listener of [...(this.#listeners[type] ?? [])]) {
      listener(payload);
    }
  }
}
