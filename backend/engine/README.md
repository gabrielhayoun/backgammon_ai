# backgammon-engine

The rules of backgammon as a pure Python library, with no runtime dependencies and no I/O. Every other package (server, AI, training, SDK) builds on it. It never depends on them.

It will provide, from milestone M1:

- immutable value objects: board, dice, cube and match settings;
- legal-move generation, with a slow reference oracle that checks the fast generator;
- the legal-move graph the UI walks;
- the match decider: phases, cube, Crawford and Jacoby rules, resignations and scoring;
- GNU Backgammon position and match ID codecs.

See ADR-002 and ADR-003 in `.knowledge/artifacts/architecture/` for the design.
