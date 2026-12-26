# Backgammon AI

A backgammon platform in the browser, built as a showcase of clean architecture. People play as guests, with no sign-up, against AI players or on one device, and anyone can watch AIs play each other.

- **A pure rules engine** with no dependencies and no I/O, tested by properties and golden positions, behind a server that decides what is legal and sends the clients a legal-move graph.
- **A FastAPI server and a React client.** Matches are event-sourced in PostgreSQL, so replays, reconnects and training data come from one log; the board is themeable, keyboard-playable and accessible.
- **AI players** from a random bot up to a TD-Gammon network that taught itself by self-play, with a cube strategy and FIBS ratings, and **Claude opponents** that choose each play and say a line about it, under a daily budget and a kill switch.
- **A live AI arena**: pick any two bots, Claude against Claude or against the network included, watch the match live and replay it afterwards.
- **Outside AIs** join through a Bot API, a Python SDK and an MCP server, with tokens that the operator issues.
- **Observable and documented**: structured logs, Prometheus metrics, an architecture overview, a decision record for every cross-cutting choice, and this site, built from the knowledge base and the code's docstrings.

The source code is on [GitHub](https://github.com/gabrielhayoun/backgammon_ai).

## Where to start

- **To see how it is put together**, read the Architecture overview, then the decision records it lists.
- **To run it**, read Setup in Getting started, then Running it in Operations.
- **To build a bot**, read the Bot API in Wire protocol, the Python bot SDK and the MCP server in AI players, and the API reference.
- **To read the code's contracts**, use the API reference: every Python package, generated from its docstrings.

```{toctree}
:maxdepth: 2
:caption: Getting started

knowledge/getting-started/index
```

```{toctree}
:maxdepth: 2
:caption: Architecture and decisions

knowledge/architecture/index
```

```{toctree}
:maxdepth: 2
:caption: Game domain

knowledge/game-domain/index
```

```{toctree}
:maxdepth: 2
:caption: AI players

knowledge/ai/index
```

```{toctree}
:maxdepth: 2
:caption: Frontend

knowledge/frontend/index
```

```{toctree}
:maxdepth: 2
:caption: Wire protocol

knowledge/protocol/index
```

```{toctree}
:maxdepth: 2
:caption: Operations

knowledge/operations/index
```

```{toctree}
:maxdepth: 2
:caption: Reference

api
```
