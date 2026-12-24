# ADR-007: SVG board with an HTML overlay

**Status**: Accepted

**Date**: 2026-12-24

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-002](ADR-002-layering-and-package-boundaries.md) (where the board's code lives), [ADR-003](ADR-003-legal-move-graph.md) (why the board holds no rules), [ADR-008](ADR-008-theme-system.md) (where its colours come from)

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-15/spec.md`, `.knowledge/artifacts/tickets/BG-15/plan.md`, `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md` (Decision 7)

## Context

The board is the centre of the interface, and it has to do several things at once:

- stay crisp at every size, from a 390 px phone, where points must be at least 24 px wide (FR-401), to a desktop screen;
- wear any theme, the six presets now and players' own themes from M3, without a reload (ADR-008);
- keep the viewer at the bottom and put the home board on either side;
- be playable with a mouse, by touch, with a pen and with the keyboard alone, and be read by screen readers (FR-412, BG-27);
- be testable through roles and names, like the rest of the interface;
- let checkers move and hit with animation later (BG-28).

Blueprint Decision 7 weighed three designs:

- **Canvas.** Fast, but it has no DOM: focus, roles, names, hit testing and test queries would all be rebuilt by hand, and repainting a theme is code.
- **Interactive SVG.** Shapes can take `tabindex`, roles and click handlers, but focus and roles inside SVG behave differently from browser to browser and from screen reader to screen reader, and clickable shapes are an anti-pattern here (TZ422).
- **SVG for the drawing, with an HTML overlay for input.**

## Decision

The board is an SVG drawing under an HTML overlay, both placed by one `BoardGeometry`.

1. **The drawing is decorative.** The SVG draws the frame, the fields, the bar, the cube rail, the trays, the points, the checkers (with the theme's marker shapes, and a count on any stack taller than its place holds), the highlights, the dice and the cube. It is `aria-hidden`, and nothing inside it can take focus.
2. **The overlay is the board's interface.** One native `button` sits exactly over each place a player points at: the 24 points, the bar and each side's tray, 27 in all. Each button is named after what its place holds, in the viewer's numbering ("Point 13: 5 White checkers"). The dice and the cube are named images placed over their drawings. The buttons are the board's only interactive elements; move input (BG-27) goes through them.
3. **One geometry, no measuring.** A `BoardGeometry` in checker diameters is both the SVG's `viewBox` and the source of the overlay's positions, given in percentages of the board. The board fills its container's width and keeps its proportions with CSS, so nothing is measured and rendering keeps no state apart from the keyboard focus. The viewer's side is always at the bottom, and the home side is mirrored in the geometry, never by a transform.
4. **One tab stop, arrow keys that follow the layout.** The 27 buttons form a single tab stop. Arrow keys move to the neighbouring place as the board is laid out (the bar belongs to both rows), Home and End go to the ends of a row, and the last button focused stays the tab stop. The focus indicator has two tones, the theme's focus colour over its surface colour, so it shows on every part of the board.
5. **Theme tokens only.** Every colour is a token of the active theme (ADR-008), through Tailwind's colour utilities on the SVG and on the HTML; the marker shapes come from the theme through `useTheme()`.
6. **No rules.** The board shows what it is given: a position view (the checkers, the dice and the cube), the viewer, the home side and optional highlights. Legal destinations reach it as highlights computed from the server's legal-move graph (ADR-003).
7. **Stable checker ids.** Checkers are drawn keyed by an id made of their side, pip number and rank in the stack, so every checker that does not move keeps its element. The animation queue (BG-28) makes ids follow a moving checker from the event stream.
8. **Tests.** Component tests find the overlay by role and name; the drawing is checked against the geometry; visual baselines and axe scans of every fixture in every preset run in the dev playground (BG-17).

## Rationale

- **HTML for semantics.** Native buttons bring roles, names, focus, keyboard activation and pointer events that behave the same in every browser and assistive technology (TY720). The SVG stays a picture, so its focus quirks never matter.
- **One source of layout.** Both layers read the same numbers, and a `viewBox` and percentages scale together without measuring the page. Rendering stays pure (TY702), behaves the same in jsdom, and a 390 px wide board has points 24.07 px wide by construction.
- **27 places.** The bar is one place in notation (`bar/22`), and only the side to move ever enters from it. The two trays are different destinations when one device plays both sides.
- **Spatial arrows over one tab stop.** A single stop keeps the board from adding 27 stops to every pass through the page (TY723); moving in the direction of the arrow matches what a sighted keyboard user sees. The buttons stay in numeric order in the DOM, which reads well with a screen reader's virtual cursor and by touch.
- **Two-tone focus.** ADR-008 checks the focus colour against the bed and the UI surface only; on the bar, the trays or the frame, one colour alone can vanish. The focus and surface colours always contrast with each other, so one of them stands out anywhere.
- **Alternatives considered:**
  - *Canvas:* no DOM semantics; every interaction and test would be built by hand.
  - *Interactive SVG:* focus and roles inside SVG are inconsistent across browsers and screen readers.
  - *HTML inside the SVG (`foreignObject`):* rendering and focus are unreliable in some browsers, and the layers become one.
  - *One button per checker:* checkers come and go with every move, so focus would jump, and there would be up to 30 stops.
  - *Measuring the container (`ResizeObserver`):* state, an effect and a second render for every size change, and a width of zero in tests.

## Consequences

### Positive

- The board is accessible and testable by role and name from the start; BG-27 adds input on the same buttons, and BG-17 scans them with axe.
- It is crisp at every size and in every theme, with no image assets.
- It renders any position the server sends, legal or not, because it holds no rules.

### Negative

- Two layers must stay aligned. Both come from one geometry, and tests check the overlay against it, but a part drawn outside the geometry would drift.
- Unit tests see positions and token classes, not looks; the visual baselines of BG-17 are needed to catch drawing regressions.
- In browse mode, screen readers keep the arrow keys for themselves; there the buttons are read in numeric order, and the arrow keys work in focus mode.
- The focus indicator needs two colours instead of one.

### Neutral

- The bar's button covers both halves of BG-14's bar; pointer input maps a place found by `hitTest` to its target.
- React Aria Components are not needed until the buttons gain press and selection behaviour (BG-27).

## Related Guidelines

**Guidelines (Y###, TY###) - what to follow:**

- **TY720-SEMANTIC-HTML-FIRST**: native buttons take the input; the SVG is decorative.
- **TY722-NAMES-ROLES-AND-STATES**: every button is named after what it holds, and a highlight adds a word, not only a colour.
- **TY723-KEYBOARD-AND-FOCUS**: one tab stop, arrow keys that follow the layout, a visible focus.
- **TY703-LOGIC-OUTSIDE-COMPONENTS**: the geometry, the targets and the keyboard movement are pure functions in `src/domain`.
- **TY707-STABLE-KEYS**: checkers are keyed by their ids.
- **Y102-SEPARATION-OF-CONCERNS**: the drawing draws, the overlay interacts, the domain computes.

**Anti-patterns (Z###, TZ###) - what to avoid:**

- **TZ422-CLICKABLE-NON-INTERACTIVE-ELEMENTS**: no click handler ever goes on an SVG shape.
- **TZ420-RULES-IN-COMPONENTS**: the board never decides what is legal.
- **TZ402-INDEX-OR-RANDOM-KEYS**: checkers are never keyed by their index.

## References

- `frontend/src/shared/board/` (the component), `frontend/src/domain/board/` (geometry, targets, keyboard movement) and the Board section of `frontend/README.md`
- [WAI-ARIA Authoring Practices: developing a keyboard interface](https://www.w3.org/WAI/ARIA/apg/practices/keyboard-interface/)
- [WCAG 2.2: Focus Appearance](https://www.w3.org/TR/WCAG22/#focus-appearance)
