import type { Page } from "@playwright/test";

// The checks of the accessibility sweep (BG-77) that axe does not make, each one read
// from the page the way the criterion words it. Every check returns the problems it
// found, as sentences: an empty list is a pass. They run in the page, so they say what a
// person's browser does, not what the source says.

/** The most Tab presses a page is walked with: the header, then what the page offers. */
const MOST_TABS = 25;

/**
 * Whether every landmark and heading is where the page's structure needs it (WCAG 1.3.1,
 * 2.4.1, 2.4.6): one `h1`, no heading level skipped, one `main`, a labelled `nav` and a
 * `banner`, and no text outside a landmark.
 *
 * @param page - A page, fully rendered.
 * @returns What is out of order.
 */
export async function structureProblems(page: Page): Promise<readonly string[]> {
  return page.evaluate(() => {
    const problems: string[] = [];
    const headings = [
      ...document.querySelectorAll(
        "h1, h2, h3, h4, h5, h6, [role='heading']:not(h1,h2,h3,h4,h5,h6)",
      ),
    ].filter(
      (element) => element.closest("[inert], [hidden], [aria-hidden='true']") === null,
    );
    const levelOf = (element: Element): number =>
      element.tagName.startsWith("H")
        ? Number(element.tagName.slice(1))
        : Number(element.getAttribute("aria-level") ?? "2");
    const levels = headings.map(levelOf);
    const ones = levels.filter((level) => level === 1).length;
    if (ones !== 1) {
      problems.push(`the page has ${String(ones)} h1 headings, not one`);
    }
    let previous = 0;
    for (const [index, level] of levels.entries()) {
      if (level > previous + 1) {
        problems.push(
          `heading "${(headings[index]?.textContent ?? "").trim().slice(0, 40)}" is an h${String(level)} after an h${String(previous)}`,
        );
      }
      previous = level;
    }
    const count = (selector: string): number =>
      document.querySelectorAll(selector).length;
    if (count("main, [role='main']") !== 1) {
      problems.push(
        `the page has ${String(count("main, [role='main']"))} main landmarks`,
      );
    }
    if (count("header, [role='banner']") < 1) {
      problems.push("the page has no banner");
    }
    for (const nav of document.querySelectorAll("nav, [role='navigation']")) {
      if (!nav.hasAttribute("aria-label") && !nav.hasAttribute("aria-labelledby")) {
        problems.push("a navigation landmark has no name");
      }
    }
    const outside = [...document.body.querySelectorAll("*")].filter(
      (element) =>
        element.children.length === 0 &&
        element.textContent.trim() !== "" &&
        !["SCRIPT", "STYLE", "NOSCRIPT"].includes(element.tagName) &&
        element.closest(
          "header, main, footer, nav, aside, [role='banner'], [role='main'], [role='contentinfo'], [role='navigation'], [role='complementary'], [role='region'], [role='status'], [role='alert']",
        ) === null,
    );
    for (const element of outside.slice(0, 3)) {
      problems.push(
        `"${element.textContent.trim().slice(0, 40)}" is outside every landmark`,
      );
    }
    return problems;
  });
}

/**
 * Walks the page with Tab and says which focused control shows no focus indicator (WCAG
 * 2.4.7): an outline of a visible width, or a box shadow, on the element that has the
 * focus. A control inside the board is the overlay's button, whose indicator is its
 * own.
 *
 * @param page - A page, fully rendered, with the focus at its start.
 * @returns The controls that show nothing when focused.
 */
export async function focusProblems(page: Page): Promise<readonly string[]> {
  const bare = new Set<string>();
  const seen = new Set<string>();
  for (let tab = 0; tab < MOST_TABS; tab += 1) {
    await page.keyboard.press("Tab");
    const state = await page.evaluate(() => {
      const element = document.activeElement;
      if (element === null || element === document.body) {
        return null;
      }
      const style = getComputedStyle(element);
      const outlined =
        style.outlineStyle !== "none" && Number.parseFloat(style.outlineWidth) > 0;
      const shadowed = style.boxShadow !== "none";
      const name = (
        element.getAttribute("aria-label") ??
        (element.textContent || element.tagName)
      )
        .trim()
        .slice(0, 40);
      return {
        name: `${element.tagName.toLowerCase()} "${name}"`,
        visible: outlined || shadowed,
      };
    });
    if (state === null) {
      break;
    }
    if (seen.has(state.name) && seen.size > 3) {
      // The focus came round to a control it has already visited.
      break;
    }
    seen.add(state.name);
    if (!state.visible) {
      bare.add(state.name);
    }
  }
  return [...bare].map((name) => `${name} shows no focus indicator`);
}

/**
 * Whether the page fits a window without scrolling sideways (WCAG 1.4.4, 1.4.10): called
 * with the window set to 640 CSS pixels wide, which is a 1280 pixel window at 200% zoom.
 *
 * @param page - A page, fully rendered.
 * @returns How far the page is wider than the window, when it is.
 */
export async function overflowProblems(page: Page): Promise<readonly string[]> {
  const wider = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  return wider > 0 ? [`the page is ${String(wider)} px wider than the window`] : [];
}

/** The styles of WCAG 1.4.12's text spacing, which a person's own style sheet may apply. */
export const TEXT_SPACING_CSS = `
  * { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; }
  p { margin-bottom: 2em !important; }
`;

/**
 * Whether text is cut off when the spacing is increased (WCAG 1.4.12): an element that
 * clips its overflow, holds text, and has more content than it shows. The page must have
 * the spacing styles applied.
 *
 * @param page - A page with {@link TEXT_SPACING_CSS} applied.
 * @returns The elements whose text is clipped.
 */
export async function clippedTextProblems(page: Page): Promise<readonly string[]> {
  return page.evaluate(() => {
    const problems: string[] = [];
    for (const element of document.body.querySelectorAll("*")) {
      if (
        element.closest("svg, [inert]") !== null ||
        element.textContent.trim() === ""
      ) {
        continue;
      }
      // Text for screen readers only is clipped to a pixel on purpose.
      const box = element.getBoundingClientRect();
      if (box.width <= 1 || box.height <= 1) {
        continue;
      }
      const style = getComputedStyle(element);
      const clipsX = ["hidden", "clip"].includes(style.overflowX);
      const clipsY = ["hidden", "clip"].includes(style.overflowY);
      const tooTall = clipsY && element.scrollHeight > element.clientHeight + 1;
      const tooWide = clipsX && element.scrollWidth > element.clientWidth + 1;
      if (tooTall || tooWide) {
        problems.push(
          `${element.tagName.toLowerCase()} "${element.textContent.trim().slice(0, 40)}" clips its text`,
        );
      }
    }
    return problems.slice(0, 5);
  });
}

/**
 * Whether anything still moves under `prefers-reduced-motion: reduce` (WCAG 2.3.3, 2.2.2):
 * the CSS animations and transitions that run, which the page may start only when it has
 * not been asked to hold still. An animation that has finished or is paused is fine.
 *
 * @param page - A page, fully rendered, in a context that asks for reduced motion.
 * @returns The animations that are running.
 */
export async function motionProblems(page: Page): Promise<readonly string[]> {
  const found = await page.evaluate(() =>
    document
      .getAnimations()
      .filter((animation) => {
        const duration = animation.effect?.getComputedTiming().duration;
        return (
          animation.playState === "running" &&
          typeof duration === "number" &&
          duration > 1
        );
      })
      .map((animation) => {
        const target =
          animation.effect instanceof KeyframeEffect ? animation.effect.target : null;
        const name =
          animation instanceof CSSAnimation
            ? animation.animationName
            : animation instanceof CSSTransition
              ? animation.transitionProperty
              : "an animation";
        return `${name} runs on ${target?.tagName.toLowerCase() ?? "an element"} under reduced motion`;
      }),
  );
  return [...new Set(found)];
}
