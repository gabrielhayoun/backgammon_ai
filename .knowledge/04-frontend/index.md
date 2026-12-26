# Frontend

## 01-overview.md - Frontend Overview
What the browser client is made of, the rule that it implements no game rules and only walks the server's legal-move graph, the four layers and what each may import, the routes, the guest session, and how the client is run and tested.

## 02-board.md - The Board
The board's pure model (geometry in checker diameters, orientation, positions, checker ids, targets), how `Board` draws it as an SVG under an HTML overlay of native buttons with spoken names, motion, and the fixtures and the dev playground that exercise it.

## 03-themes.md - Themes
Themes as versioned data: the closed `ThemeV1` schema, backgrounds, checker markers, the six presets and their contrast guarantees, applying a theme with CSS variables, the guest's preferences in the browser, the theme editor with its colour-blind preview, sharing a theme as a file or a link, and adding a token.

## 04-move-input.md - Move Input
How a turn is played without rules in the client: walking the legal-move graph, the move-input reducer and its four states, click, drag, typed notation and keyboard input, hot-seat orientation, the action bar and the shortcuts.

## 05-session-layer.md - The Session Layer
How the page talks to the server: the generated and parsed wire, the app shell, REST and its errors, the `WsClient` with its reconnect rules, the `GameSession` and the watcher's session, the game room with its commentary, the animation queue and sound, and how the network edge is faked in tests.

## 06-accessibility.md - Accessibility
How the board, the keyboard play, the live regions, the motion and the colours are made usable, and how each is tested: axe in component tests, in the browser suite and in the stack suite.
