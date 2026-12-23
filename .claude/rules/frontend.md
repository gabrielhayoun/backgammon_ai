---
paths:
  - "frontend/**"
---

# Frontend rules

These complement `AGENTS.md`; the standard IDs refer to `.claude/context/coding-standards.md`.

- **The client never implements game rules.** It walks the legal-move graph the server sends after each roll and submits the chosen leaf id (ADR-003). If you need a rule in TypeScript, the server is missing a field.
- **Layering.**
  - Imports flow `app` → `features` → `shared` → `domain`, enforced by `eslint-plugin-boundaries` (TY204).
  - A feature exposes only its `index.ts`.
- **Types.**
  - Strict TypeScript (TY100). Model variants as discriminated unions (TY106) with exhaustive switches (TY400).
  - Use branded ids (TY107) and no enums (TY109).
  - Data is read-only by default (TY300).
- **Boundaries.** Validate everything that crosses the network with the generated Zod schemas (TY405). Generated code under `src/shared/api/generated/` is never edited by hand.
- **Classes for services, functions for components.** `WsClient`, `GameSession`, `BoardGeometry` and `MoveGraph` are classes; React components and hooks stay idiomatic.
- **No default exports** in `src/`. Config files are the exception.
- **Tests.** Query by role and text, not test ids or internals (Z300). Mock only the network edge, with MSW (TY604).
- **Before handing off:** `make lint-frontend typecheck-frontend test-frontend` must be green.
