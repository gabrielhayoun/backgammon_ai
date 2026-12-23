# ADR-006: Contract code generation

**Status**: Accepted

**Date**: 2026-12-23

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-001](ADR-001-toolchain-and-workspace.md) (the two toolchains this bridges), [ADR-002](ADR-002-layering-and-package-boundaries.md) (where `backgammon_protocol` sits), [ADR-005](ADR-005-real-time-protocol.md) (the messages being described)

**Related Specs/Plans**: `.knowledge/artifacts/requirements/backgammon-platform-prd.md`, `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`

## Context

The Python server and the TypeScript client share every REST body and every WebSocket message: commands, events, snapshots, and decision requests that carry move graphs. Types kept by hand on both sides drift apart, and the drift only shows at runtime, as a field that is quietly `undefined`.

The client must not trust what arrives over the network (TY405), and it maps wire data to branded domain types (TY107). FastAPI describes its REST routes in OpenAPI automatically, but not WebSocket messages. Both test suites also need the same example data (positions, legal plays, graphs, event streams), so that pytest and Vitest agree on what a message looks like.

## Decision

1. **One source.** Pydantic v2 models in `backgammon_protocol` define every wire type, REST and WebSocket alike. The server validates incoming messages with the same models.
2. **One document.** A backend `export-contracts` command writes `contracts/openapi.json`: the FastAPI OpenAPI document, with the WebSocket unions added as named schemas, so a single file describes the whole contract.
3. **A generated client.** `@hey-api/openapi-ts`, pinned to an exact version, generates the typed SDK, the Zod validators and the TanStack Query options into `frontend/src/shared/api/generated/`. `make gen-types` (from M2) runs the export and the generator.
4. **Committed, never edited by hand.** The OpenAPI document and the generated code are committed, marked `linguist-generated` so that pull-request diffs stay readable, and only ever changed by regenerating them.
5. **Validation at the boundary.** The client parses every WebSocket frame and REST response with the generated Zod schemas before application code sees it, then maps the data to branded domain types in `src/shared`.
6. **A drift check.** CI regenerates the document and the client, and fails if either differs from what is committed.
7. **Shared golden fixtures.** `contracts/fixtures/` holds JSON examples: positions with their legal plays and graphs, notation, event streams. pytest checks that the engine and the protocol still produce and accept them, and Vitest checks that the client parses and renders them.
8. **Breaking changes bump `protocol_version`** (ADR-005), and new fields are added as optional first.

## Rationale

- **Python as the source.** The server is authoritative and already validates with Pydantic, which produces JSON Schema natively. Defining the types in TypeScript first would put the contract on the side that does not enforce it.
- **OpenAPI as the exchange format.** It is a standard, it reads well in a pull-request diff, and it also feeds the REST reference that bot authors read.
- **Hey API.** One generator produces the SDK, the Zod schemas and the Query options from one configuration. It is pinned exactly because a new generator version changes the generated code, so upgrades are deliberate pull requests that regenerate.
- **Runtime validation.** Types vanish at runtime. Parsing catches a client and a server from different builds, or a proxy that mangles a frame, at the point of entry.
- **Alternatives considered:**
  - *Hand-written TypeScript types:* drift is only found in production.
  - *TypeScript or Zod first, generating Pydantic:* the contract would live on the side that does not enforce it.
  - *AsyncAPI for the WebSocket part:* the proper standard for message channels, but it means a second document and a second generator; folding the unions into OpenAPI keeps one pipeline.
  - *Protobuf or gRPC-Web:* binary frames are harder to inspect in browser tools, and the models would be duplicated in another schema language.

## Consequences

### Positive

- A protocol change is made once, in Python, and reaches TypeScript through code generation.
- A mismatch fails compilation or CI instead of failing in production.
- The REST reference in the docs comes from the same document.
- The shared fixtures keep both test suites honest.

### Negative

- Generated code lives in the repository.
- Code generation is one more step after a protocol change; forgetting it fails CI.
- Parsing every frame costs a little CPU on the client.
- OpenAPI has no notion of channels, so which socket carries which union is conveyed by naming and documented in the docs.

### Neutral

- `contracts/` is the only folder both halves read. Only the export writes `openapi.json`; fixtures change only together with the behaviour they pin down.
- The contract's diff in a pull request doubles as its change log.

## Related Guidelines

**Guidelines (Y###, PY###, TY###) - what to follow:**

- **TY405-VALIDATE-BOUNDARIES**: every frame and response is parsed at the network boundary.
- **TY107-BRANDED-TYPES**: ids from the wire become branded types once parsed.
- **TY106-DISCRIMINATED-UNIONS**: the generated message unions keep the `type` discriminator.
- **PY107-LITERAL-TYPES**: discriminator fields are `Literal` values in the Pydantic models.

**Anti-patterns (Z###, PZ###, TZ###) - what to avoid:**

- **TZ103-UNSAFE-TYPE-ASSERTION**: wire data is parsed, never cast with `as`.
- **TZ100-OVERUSE-ANY**: unknown data starts as `unknown` and is parsed, never typed as `any`.
- **Z200-LEAKY-ABSTRACTION**: the contract has its own models; engine internals and database rows never appear on the wire.
- **Z303-OVER-MOCKING**: tests use the shared fixtures, and mock only the network edge, instead of hand-written imitations of the other side.

## References

- `.claude/rules/contracts.md` and `.gitattributes`
- [Hey API openapi-ts](https://heyapi.dev/)
- [Pydantic: JSON Schema](https://docs.pydantic.dev/latest/concepts/json_schema/)
- [OpenAPI Specification 3.1](https://spec.openapis.org/oas/v3.1.0)
