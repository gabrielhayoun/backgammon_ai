# API reference

Generated from the reStructuredText docstrings by sphinx-autoapi, so it cannot drift from the code. Each package of the workspace has its own section:

- `backgammon_engine`: the pure rules engine.
- `backgammon_protocol`: the wire contract, its models and mappers.
- `backgammon_ai`: the policy and agent contracts, the bots, the process pool, the TD network and the LLM players.
- `backgammon_server`: the use cases, the ports, the adapters, the API and the composition root.
- `backgammon_training`: the offline TD(λ) training, the gate and the promotion of a champion.
- `backgammon_bot`: the Python bot SDK.
- `backgammon_mcp`: the MCP server.

```{toctree}
:maxdepth: 1
:glob:

reference/*/index
```
