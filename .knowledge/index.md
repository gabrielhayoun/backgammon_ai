# Knowledge Base Index

## 00-getting-started - Getting Started
Onboarding for contributors: prerequisites and setup, a tour of the repository, and the daily workflow from ticket to pull request.

## 01-game-domain - Game Domain
The rules engine's vocabulary and invariants, its move rules pinned down by hand-verified golden positions, the fast move generator, the legal-move graph that the interface walks, the event-sourced match flow, and GNU Backgammon's Position and Match IDs.

## 02-protocol - Wire Protocol
The wire contract between the server and its clients: the WebSocket handshake and reconnect, a reference of every message, the REST API with its guest sessions, the bot tokens that the operator issues, and the Bot API that outside AIs play through.

## 03-ai - AI Players
The bots and how they are measured: the policy and agent contracts, the process pool, the ladder from Random to the TD-Gammon network (heuristic, PubEval, n-ply search, the network, its training and champion, the cube strategy and the FIBS ratings), the arena, the Claude and ChatGPT players with the recorded LLM tournament, and the Python bot SDK and the MCP server that let outside AIs play.

## 04-frontend - Frontend
The browser client: what it is made of and the rule that it implements no game rules, the board, the themes and the theme editor, move input, the session layer that talks to the server, and accessibility.

## 05-operations - Operations
Running the platform: the ways to run it, every setting, the operator's guide, how to read the logs and the metrics, deployment with how the documentation site is built and published, and the server's performance targets and the benchmark behind them.

## artifacts - Workflow Artifacts
Design documents, specs, plans, blueprints, and architecture decisions produced by agent workflows
