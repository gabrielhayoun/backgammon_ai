# Knowledge Base Index

## 00-getting-started - Getting Started
Onboarding for contributors: prerequisites and setup, a tour of the repository, and the daily workflow from ticket to pull request.

## 01-game-domain - Game Domain
The rules engine's vocabulary (its value objects, how the board counts checkers in each side's own pip numbers, and the invariants every value enforces), its move rules, each pinned down by hand-verified golden positions, the fast move generator with its benchmark, the legal-move graph that the interface walks, the event-sourced match flow with its generated state diagram, and GNU Backgammon's Position and Match IDs.

## 02-protocol - Wire Protocol
The wire contract between the server and its clients: the WebSocket messages and REST bodies that `backgammon_protocol` defines, how a connection says hello, catches up and sends commands, the mappers from engine values, the JSON Schema export and the golden protocol fixtures, a reference of every message, the REST API with its guest sessions, the bot tokens that the operator issues to outside AIs, and the Bot API they play through.

## 03-ai - AI Players
The bots' two contracts, a synchronous policy and an asynchronous agent, with the decisions they share and how policy bots answer resignation offers; the process pool that runs policies within a deadline and heals itself; the ladder of bots, with Tesauro's PubEval as its published benchmark; and the arena that measures them, where a person can also play a bot from the terminal; the heuristic bot, with its evaluation and the baseline cube rule; and the Claude opponent, with its structured call, its fallbacks and its cost controls; and the n-ply search, with its evaluator contract, the fast search with its batches, transposition table and time budget, and the gate where 1-ply beats 0-ply; and the Python bot SDK, with its `Bot` protocol, its cliventputs and theiransports, and the runnevaluator that keeps a bot from sending a decision twice. The TD-Gammon rung has pages too: its network and model files, its offline training, and the gate that committed its first champion; its cube strategy; and the FIBS ratings of the bots, from round-robins; and the LLM players, a ChatGPT player beside Claude with one arena bot for each model, recorded games and a spend guard.

## artifacts - Workflow Artifacts
Design documents, specs, plans, blueprints, and architecture decisions produced by agent workflows
