# Backgammon AI: frontend

The browser client of the backgammon platform. For now it is a skeleton: a landing
placeholder, with the tooling in place. The board arrives in milestone M1.

## Stack

- React 19 with React Compiler (Babel plugin, run through `@rolldown/plugin-babel`)
- TypeScript 6, strict (`noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`,
  `erasableSyntaxOnly`, …)
- Vite 8: dev server and preview on <http://localhost:3000>
- Vitest 5 with jsdom, Testing Library and `@vitest/coverage-v8`
- ESLint 9 (typescript-eslint `strictTypeChecked`, react-hooks, react-refresh,
  jsx-a11y `strict`, boundaries) and Prettier (88 columns)
- npm, Node 24 (see `.node-version` at the repository root)

## Scripts

Run them from `frontend/`, after `npm ci`.

| Script                  | What it does                        |
| ----------------------- | ----------------------------------- |
| `npm run dev`           | Start the dev server on port 3000   |
| `npm run build`         | Type-check, then build to `dist/`   |
| `npm run preview`       | Serve `dist/` on port 3000          |
| `npm run lint`          | ESLint, failing on any warning      |
| `npm run format`        | Format every file with Prettier     |
| `npm run format:check`  | Check formatting without writing    |
| `npm run typecheck`     | `tsc -b`, no emit                   |
| `npm run test`          | Run the unit tests once             |
| `npm run test:watch`    | Run the unit tests in watch mode    |
| `npm run test:coverage` | Run the unit tests with V8 coverage |

## Layering

Imports flow one way: `app` → `features` → `shared` → `domain`.
`eslint-plugin-boundaries` enforces it (TY204):

| Folder           | May import                                                          |
| ---------------- | ------------------------------------------------------------------- |
| `src/app`        | `features` (through their `index.ts`), `shared`, `domain`, `styles` |
| `src/features/*` | `shared`, `domain`, `styles` (never another feature)                |
| `src/shared`     | `domain`                                                            |
| `src/domain`     | nothing: pure TypeScript                                            |
| `src/styles`     | nothing                                                             |
| `src/test`       | any layer; only test files may import it                            |

`src/main.tsx` only mounts the app and loads the global styles. Default exports are
not allowed in `src/`.

## Game rules live on the server

The client never implements backgammon rules. After each roll the server sends a graph
of the legal moves. The UI walks that graph for clicks, drags, undo and confirm, then
submits the id of the chosen leaf. If the UI seems to need a rule, the server is
missing a field.
