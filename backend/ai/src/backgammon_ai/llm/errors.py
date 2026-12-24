"""The Claude agent's errors: a branch of the AI package's hierarchy.

Every error here is a :class:`ClaudeError`, itself an
:class:`~backgammon_ai.errors.AiError`, so a caller can catch the Claude agent's errors
alone, or the whole package's. The agent answers each of them with its fallback's
decision (ADR-014):

- :class:`ClaudeCallError`: the Messages API call failed, after the client's retry: the
  API answered with an error, or could not be reached;
- :class:`ClaudeTimeoutError`: the call timed out, after the retry;
- :class:`InvalidReplyError`: Claude's answer is not the JSON object it was asked for.
  Like the package's other invalid values, it is also a :class:`ValueError`.

A setting the agent cannot work with raises the package's
:class:`~backgammon_ai.errors.InvalidConfigurationError`.
"""

from backgammon_ai.errors import AiError

__all__ = ["ClaudeCallError", "ClaudeError", "ClaudeTimeoutError", "InvalidReplyError"]


class ClaudeError(AiError):
    """Base class of the Claude agent's errors."""


class ClaudeCallError(ClaudeError):
    """The Messages API call failed, after the client's retry.

    The API answered with an error status, or the connection failed. The message names
    what is known (the status and the request's id), never the key or the prompt.
    """


class ClaudeTimeoutError(ClaudeCallError):
    """The Messages API call timed out, after the client's retry."""


class InvalidReplyError(ClaudeError, ValueError):
    """Claude's answer is not the JSON object it was asked for.

    The text is not JSON, not an object, lacks a field or has another one, or a field
    has the wrong type. The message says what is wrong, never the text itself.
    """
