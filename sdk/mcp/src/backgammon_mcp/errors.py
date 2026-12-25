"""What can go wrong in the MCP server, as one hierarchy (BG-61, PY501).

Two kinds of failure matter, and they go to different readers:

- :class:`ConfigurationError` stops the server before it serves: the person who
  registered it reads it on standard error;
- :class:`ToolRefusal` ends one tool call: the language model that made the call reads
  it as the tool's error, so it is worded for the model, says why the call was not done
  and, wherever it can, what the model may do instead.

No message holds the bot's token: the SDK's errors never do, and nothing here adds it.
"""

__all__ = ["ConfigurationError", "McpServerError", "ToolRefusal"]


class McpServerError(Exception):
    """The base of every error the MCP server raises on purpose."""


class ConfigurationError(McpServerError):
    """The server cannot start: its environment lacks what it needs."""


class ToolRefusal(McpServerError):  # noqa: N818 (a refusal is a result, not a fault)
    """A tool call that is not done, with the reason and what to do instead.

    The server turns it into the MCP tool error that the model reads. Whatever raised
    it, the platform's state is as the call found it: a refused action was never
    applied.
    """
