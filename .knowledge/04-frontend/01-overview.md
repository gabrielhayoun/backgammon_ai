# Frontend Overview

The browser client of the platform: a React single-page app in `frontend/` that a guest uses to play the bots, watch the arena, review finished games and choose a look. It is a thin client by design. This chapter distils what `frontend/README.md` documents in full, for a reader who wants the shape before the detail.

## What it is made of

| Area | Choice |
|---|---|
| UI | React 19 with the React Compiler; function components and hooks, classes only for services |
| Language | TypeScript in strict mode, with `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes` |
| Build and dev server | Vite; the dev server proxies `/api` and `/ws` to the API, so the page, its cookie and its socket share one origin |
| Styling | Tailwind CSS 4, whose only colours are the theme's tokens |
| Server state | TanStack Query for REST, TanStack Router for routes, Zustand vanilla stores for a match's live state |
| Validation | Zod 4, with the schemas generated from the server's OpenAPI document |
| Tests | Vitest and Testing Library with MSW at the network edge, Playwright with axe in four browser profiles |

## The rule that shapes it

**The client never implements game rules** (ADR-003, in the Architecture chapter). After each roll the server sends a graph of the legal moves; the interface walks that graph for clicks, drags, undo and confirm, and submits the id of the chosen leaf. If the interface seems to need a rule, the server is missing a field. This is why the whole client can be small, and why a bot, a browser and an MCP client all play through the same commands.

## Layers

Imports flow one way, and `eslint-plugin-boundaries` fails the build when one goes the other way.

```mermaid
flowchart LR
    app["app<br/>composition root, routes"] --> features["features<br/>play, game, history, replay,<br/>arena, bots, settings, landing"]
    features --> shared["shared<br/>board, ws, game-session, api,<br/>theme, preferences, animation"]
    shared --> domain["domain<br/>board, move, theme, replay:<br/>pure TypeScript"]
```

- `domain` is pure TypeScript with no framework: the board's geometry, the move graph and its reducer, the theme schema and its contrast checks, the replay model.
- `shared` holds what features have in common: the `Board`, the socket client, the game session, the generated API client, the theme provider and the preferences.
- `features` are the screens. A feature exposes only its `index.ts`, never imports another feature, and knows no routes: it receives link builders and callbacks.
- `app` builds the services once (`createAppContext`), wires the router and renders the theme the guest chose.
- `fixtures` (the board's test positions) and `dev` (the playground) sit beside the layers. Production code may import neither, and the production build fails if either reaches the bundle.

## Routes

| Route | What it shows |
|---|---|
| `/` | The landing page: what the project is, three ways in, and a hero board that replays a recorded match |
| `/play` | The new-game form with its bot picker, beside the board in the opening position |
| `/matches/$matchId` | The game room |
| `/matches/$matchId/replay?frame=N` | A match's replay at the event numbered `N`, with the network's win-probability chart |
| `/history` | The guest's matches, newest first |
| `/arena` and `/arena/$matchId` | Two bot pickers and the live and recent exhibitions; the read-only watch view |
| `/leaderboard` | The bots by rating, with their points per game against PubEval |
| `/settings` and `/settings/theme` | The theme picker, the animation speed and sound; the theme editor |

A guest session is created on first use (`POST /api/v1/guest-sessions`) and renewed when the server answers `NOT_AUTHENTICATED` or closes a socket with 4401. The room's errors have pages of their own: no such match, not your match, and a load that can be tried again.

## The rest of this chapter

- **Board** (`02-board.md`): the geometry, the two-layer drawing and the fixtures.
- **Themes** (`03-themes.md`): themes as data, the presets, the editor and the tokens.
- **Move input** (`04-move-input.md`): walking the legal-move graph, drags, typed moves and the shortcuts.
- **The session layer** (`05-session-layer.md`): REST, the socket client, the game session, commentary and animation.
- **Accessibility** (`06-accessibility.md`): how the board, the colours and the motion are made usable, and how it is tested.

The frontend's quality budgets (the Lighthouse scores and the bundle's size) are kept with their checks in `frontend/README.md`.

## Running and testing

`make dev` serves the frontend on port 3000 beside `make api`. `make lint-frontend typecheck-frontend test-frontend` is the unit-level gate, with coverage thresholds by layer (domain at least 95%, shared at least 90%, features at least 80%). `make e2e` runs the Playwright suite here, `make e2e-docker` runs it in the Linux image where screenshots are compared, and `make e2e-stack` plays real games against the production image with PostgreSQL. The Daily workflow page of Getting started has the commands.
