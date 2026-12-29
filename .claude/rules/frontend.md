---
paths:
  - "frontend/**"
---

# Frontend rules

These complement `AGENTS.md`; the standard IDs (Y/Z, PY/PZ, TY/TZ) cite the author's coding-standards catalogue, which is not published with the repository.

- **The client never implements game rules.** It walks the legal-move graph the server sends after each roll and submits the chosen leaf id (ADR-003). If you need a rule in TypeScript, the server is missing a field.
- **Layering.**
  - Imports flow `app` → `features` → `shared` → `domain`, enforced by `eslint-plugin-boundaries` (TY204).
  - A feature exposes only its `index.ts`.
  - `src/fixtures` (board fixtures) and `src/dev` (dev-only pages such as the playground, each with its own HTML page under `dev/`) sit beside the layers: tests and dev pages may import the fixtures, production code imports neither, and `vite build` fails if either reaches the bundle (Z308).
- **Types.**
  - Strict TypeScript (TY100). Model variants as discriminated unions (TY106) with exhaustive switches (TY400).
  - Use branded ids (TY107) and no enums (TY109).
  - Data is read-only by default (TY300).
- **Boundaries.** Validate everything that crosses the network with the generated Zod schemas (TY405). Generated code under `src/shared/api/generated/` is never edited by hand.
- **Colours come from the theme (ADR-008).** Use the `--theme-*` variables or the Tailwind colours mapped from them (`bg-ui-surface`, `fill-points-odd`), never a literal colour; Tailwind's default palette is removed. A theme enters the app only through `parseTheme`, and components render inside a `ThemeProvider`.
- **The board is `Board` from `src/shared/board` (ADR-007).** Its SVG is decorative; input, focus and names go through the overlay's buttons, never through SVG shapes (TZ422). Layout comes from `BoardGeometry`, keyboard movement from `moveFocus`, and legal destinations reach the board as `highlights` built from the move graph.
- **Classes for services, functions for components.** `WsClient`, `GameSession`, `BoardGeometry` and `MoveGraph` are classes; components and hooks follow the React rules TY7xx and avoid TZ4xx: pure renders (TY702), no rules or services in components (TY703), one owner per piece of state (TY710), effects only for synchronisation (TY714), accessible widgets (TY720 to TY725).
- **No default exports** in `src/`. Config files are the exception.
- **Tests.** Query by role and text, not test ids or internals (TY740, Z300). Mock only the network edge, with MSW (TY741, TY604).
- **Browser tests** live in `e2e/` (Playwright, four profiles), and query by role and name too. `e2e/stack/` plays real games against a running server (`make e2e-stack`): its specs must work for any dice, so they read the legal moves the page offers (`, can move`, `, highlighted`) and never assume a roll. Screenshots are compared only in the Linux image: never commit baselines made on another machine; regenerate them with `make e2e-update`.
- **Before handing off:** `make lint-frontend typecheck-frontend test-frontend` must be green; when the board, a preset, a fixture or the playground changed, `make e2e-docker` too; when what a player does in the game room changed, `make e2e-stack`.
