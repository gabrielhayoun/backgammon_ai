"""The error of the server benchmark (BG-75)."""

__all__ = ["BenchmarkError"]


class BenchmarkError(Exception):
    """The benchmark could not run, or the server did not answer as it must.

    A refused command, a match that never finishes, a server that does not start: a
    run with such a failure has no numbers worth printing, so it stops with this.
    """
