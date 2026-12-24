"""The adapters that implement the application's ports.

In M2 everything lives in the process: the in-memory database and its units of work,
the dice sources, the system clock, random ids, and the in-process buses of events and
of pending decisions. The PostgreSQL store of M3 lives in
:mod:`backgammon_server.infrastructure.postgres`, checked by the same repository
contract suite (ADR-009). Only the composition root, :mod:`backgammon_server.main`,
imports this package (ADR-002).
"""
