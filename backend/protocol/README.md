# backgammon-protocol

The wire contract of the backgammon platform: the single definition of everything that crosses the network between the server and its clients (browsers, bots and, later, the MCP server). It depends on the engine and Pydantic only.

It provides:

- the WebSocket messages, as two unions discriminated on `type`: `ClientMessage` (`hello`, `roll`, `submit_play`, `offer_double`, `respond_double`, `offer_resign`, `respond_resign`, `ready`) and `ServerMessage` (`snapshot`, `event`, `ack`, `error`, `presence`, `decision_required`), with `PROTOCOL_VERSION`;
- the values they carry: the match snapshot, the match events and the legal-move graph;
- the REST bodies of the playable slice, and of a guest's match history and the replay of a match (`MatchHistory`, `MatchReplay`);
- mappers from engine values to those wire values;
- a deterministic JSON Schema export, from which the TypeScript client is generated.

The models are strict, frozen and closed to extra fields: what they accept is what their JSON Schema states. See the "Wire protocol" chapter in `.knowledge/02-protocol/`, and ADR-005 and ADR-006 in `.knowledge/artifacts/architecture/`.
