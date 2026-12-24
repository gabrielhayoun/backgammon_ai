---
paths:
  - "contracts/**"
  - "backend/protocol/**"
  - "frontend/src/shared/api/generated/**"
---

# Contract rules

- **The Pydantic models in `backgammon_protocol` are the single source of the wire contract** (ADR-006). REST DTOs and WebSocket message unions are defined there and nowhere else.
- **Generated artefacts are never edited by hand:**
  - `contracts/openapi.json`;
  - `frontend/src/shared/api/generated/**`.
  - Regenerate them with `make gen-types` and commit the result; `make check-types` (in `make check` and CI) fails when they drift.
- **Golden fixtures in `contracts/fixtures/`** (positions, move graphs, notation) are shared by pytest and Vitest. Change a fixture only together with the behaviour it pins down.
- **Breaking changes.**
  - Bump `protocol_version` for any breaking change to a WebSocket message.
  - Add new fields as optional first.
