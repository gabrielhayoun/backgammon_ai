"""The adapters that implement the application's ports.

In M2 everything lives in the process: the in-memory database and its units of work,
the dice sources, the system clock, random ids, and the in-process buses of events and
of pending decisions. PostgreSQL adapters join in M3, checked by the same repository
contract suite. Only the composition root, :mod:`backgammon_server.main`, imports this
package (ADR-002).
"""
