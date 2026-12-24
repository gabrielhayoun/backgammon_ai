# Backgammon AI

An online backgammon platform, built as a showcase of clean architecture. It has:

- a pure rules engine;
- a FastAPI server and a React client;
- AI players, from a heuristic bot up to a TD-Gammon network that learns by self-play;
- a Bot API and an MCP server, so external AIs such as Claude can take a seat at the table.

The project is being built in milestones (M0 foundations → M6 ship). The architecture pages and the decision records below are the reference for how and why it is put together. The source code is on [GitHub](https://github.com/gabrielhayoun/backgammon_ai).

```{toctree}
:maxdepth: 2
:caption: Getting started

knowledge/getting-started/index
```

```{toctree}
:maxdepth: 2
:caption: Game domain

knowledge/game-domain/index
```

```{toctree}
:maxdepth: 2
:caption: Wire protocol

knowledge/protocol/index
```

```{toctree}
:maxdepth: 2
:caption: AI players

knowledge/ai/index
```

```{toctree}
:maxdepth: 2
:caption: Architecture

knowledge/architecture/index
```

```{toctree}
:maxdepth: 2
:caption: Reference

api
```
