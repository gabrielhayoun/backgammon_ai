/**
 * A `matchMedia` for jsdom, which has none: a platform shim, installed for every test by
 * `src/test/setup.ts` (TY741). It answers `(prefers-color-scheme: light)` and
 * `(prefers-color-scheme: dark)` from a colour scheme that tests can switch, and
 * `(prefers-reduced-motion: reduce)` from a switch of its own (BG-28); every other
 * query does not match. The scheme is light and motion is not reduced until a test
 * changes them, and both are reset after each test.
 */

type PreferredColorScheme = "light" | "dark";

const COLOR_SCHEME_QUERY = /^\(\s*prefers-color-scheme:\s*(light|dark)\s*\)$/;
const REDUCED_MOTION_QUERY = /^\(\s*prefers-reduced-motion:\s*reduce\s*\)$/;

class ShimMediaQueryList extends EventTarget {
  readonly media: string;
  onchange: ((event: Event) => void) | null = null;
  readonly #evaluate: (media: string) => boolean;

  constructor(media: string, evaluate: (media: string) => boolean) {
    super();
    this.media = media;
    this.#evaluate = evaluate;
  }

  get matches(): boolean {
    return this.#evaluate(this.media);
  }

  /** The deprecated listener API, which some libraries still call. */
  addListener(listener: (event: Event) => void): void {
    this.addEventListener("change", listener);
  }

  removeListener(listener: (event: Event) => void): void {
    this.removeEventListener("change", listener);
  }
}

class MatchMediaShim {
  #scheme: PreferredColorScheme = "light";
  #reduceMotion = false;
  readonly #lists = new Set<ShimMediaQueryList>();

  readonly matchMedia = (media: string): ShimMediaQueryList => {
    const list = new ShimMediaQueryList(media, (query) => this.#matches(query));
    this.#lists.add(list);
    return list;
  };

  setColorScheme(scheme: PreferredColorScheme): void {
    this.#change(() => {
      this.#scheme = scheme;
    });
  }

  setReducedMotion(reduce: boolean): void {
    this.#change(() => {
      this.#reduceMotion = reduce;
    });
  }

  reset(): void {
    this.#scheme = "light";
    this.#reduceMotion = false;
    this.#lists.clear();
  }

  #change(update: () => void): void {
    const before = [...this.#lists].map((list) => [list, list.matches] as const);
    update();
    for (const [list, matched] of before) {
      if (list.matches !== matched) {
        list.dispatchEvent(new Event("change"));
      }
    }
  }

  #matches(media: string): boolean {
    const query = media.trim();
    if (REDUCED_MOTION_QUERY.test(query)) {
      return this.#reduceMotion;
    }
    return COLOR_SCHEME_QUERY.exec(query)?.[1] === this.#scheme;
  }
}

const shim = new MatchMediaShim();

/** Installs the shim as `window.matchMedia`; `src/test/setup.ts` calls it once. */
export function installMatchMediaShim(): void {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: shim.matchMedia,
  });
}

/**
 * Switches the system colour scheme the shim reports, and notifies every media query
 * whose answer changes, as a browser does.
 *
 * @param scheme - The new scheme.
 */
export function setPreferredColorScheme(scheme: PreferredColorScheme): void {
  shim.setColorScheme(scheme);
}

/**
 * Switches the system's reduced-motion setting the shim reports (BG-28), and notifies
 * every media query whose answer changes.
 *
 * @param reduce - Whether the system asks for reduced motion.
 */
export function setPrefersReducedMotion(reduce: boolean): void {
  shim.setReducedMotion(reduce);
}

/** Puts the shim back to a light scheme with no listeners; runs after each test. */
export function resetMatchMediaShim(): void {
  shim.reset();
}
