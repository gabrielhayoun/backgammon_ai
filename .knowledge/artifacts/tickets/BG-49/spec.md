# Spec: Bot users and hashed bot tokens issued by the operator

**File:** `.knowledge/artifacts/tickets/BG-49/spec.md`
**Task ID:** BG-49
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-49-bot-tokens`, uncommitted; Q001, Q006 and Q011
are worth the owner's confirmation)

---

## Overview

- **Summary.** Let outside bots in without accounts (FR-308, US-20, ADR-010). The operator,
  whoever runs the server, registers an outside bot as a user of kind bot, owned by nobody,
  issues it Bearer tokens, lists them and revokes them, all from the server's command line
  against its database. A verifier use case turns a presented token into the bot's
  `Principal`, for BG-50's Bot API to call.
- **Problem.** The Bot API (BG-50) and the SDK (BG-51) need a credential that is safe at
  rest, shown once, and revocable at once; with no accounts, only the operator can hand it
  out.
- **Goals.** Tokens of 256 random bits behind a recognisable prefix, stored as SHA-256
  hashes only; the operator's commands reachable from the command line and from nothing
  else; a verifier that is constant-time where secrets are compared, and that never lets a
  token reach a log, a `repr` or an error.

## Success Criteria

- **S001-COMMAND**: `backgammon-bots create | issue | list | revoke` works against
  `BG_DATABASE_URL`, and refuses with a clear message and exit status 1 without it (AC 1, 2).
- **S002-TOKEN**: a token is `bgb_` and 43 URL-safe characters (256 bits from `secrets`);
  only its SHA-256 hash is stored, with a 12-character display prefix (AC 3).
- **S003-VERIFY**: `VerifyBotToken` returns the bot's principal for a live token and
  refuses a malformed, unknown or revoked one, or one whose bot is gone; a revocation holds
  from the next call (AC 4, UAT-24).
- **S004-NO-HTTP**: no route and no `Application` field reaches an operator use case (AC 5).
- **S005-STORES**: the token table passes the contract suite on both backends; revision
  `0004` upgrades and downgrades (AC 8).
- **S006-DOCUMENTED**: an operator page, the `AGENTS.md` Quick Reference and
  `architecture.md` (AC 9); `make check`, `make docs` and `pre-commit` green; backend
  coverage at least 90% (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-VALUES**: `BotToken` (id, bot id, label, prefix, hash, created, last used,
  revoked), `NewToken`, `IssuedToken`; `BotTokenId` and `TokenHash` ids (PY105). The hash
  and the secret never appear in a `repr`.
- **F002-PORTS**: `BotTokenRepository` on the unit of work (`add`, `by_hash`, `by_prefix`,
  `all`, `revoke`, `touch`); `UserRepository.bots()`; `TokenSource` (`new_token`,
  `fingerprint`); `IdSource.new_bot_token_id`.
- **F003-REGISTER**: `RegisterBot.execute(name)` creates a user of kind bot, role player,
  owned by nobody; refuses an empty, over-long or unprintable name.
- **F004-ISSUE**: `IssueBotToken.execute(bot_id, label=None)` stores a token for an outside
  bot and returns the secret once, inside an `IssuedToken`; refuses an unknown user, a user
  that is not a bot, and a built-in bot.
- **F005-LIST**: `ListBots.execute()` returns every bot with its tokens, oldest first, the
  built-in ones marked.
- **F006-REVOKE**: `RevokeBotToken.execute(prefix)` revokes a token by its display prefix;
  revoking twice keeps the first revocation time.
- **F007-VERIFY**: `VerifyBotToken.execute(secret)` as in S003; it records the token's last
  use, at most once a minute.
- **F008-ADAPTERS**: in-memory and PostgreSQL repositories; `RandomTokenSource`.
- **F009-REVISION-0004**: creates `bot_tokens` with unique `token_hash` and `prefix`; the
  downgrade drops it.
- **F010-CLI**: the console script `backgammon-bots`, in `backgammon_server/bots_cli.py`,
  over the operator use cases that `main.build_operator` wires.
- **F011-WIRING**: `Application.verify_bot_token` for BG-50; the operator use cases live in
  `Operator`, which `Application` does not hold.

**Non-Functional Requirements**

- **N001-SECRET-HANDLING**: a token is printed once, by `issue`, on standard output alone;
  it is never logged, never in a `repr`, an error message, a URL or a stored column. The
  command's own messages never echo a presented argument (argparse's usage errors may
  name an extra one).
- **N002-LAYERING**: the application imports no adapter, framework or protocol model and
  draws no randomness (import-linter unchanged); `bots_cli` imports `main`, never an
  adapter.
- **N003-NO-PACKAGE**: nothing is added to `pyproject.toml` or `uv.lock`.
- **N004-SHARED-FILES**: others work on the frontend, Compose and the server's settings,
  and `backend/ai/`; the edits to `main.py`, `ports.py`, `memory.py` and the PostgreSQL
  modules are small and additive; the Makefile, the settings and the Compose files are not
  touched.

**Edge Cases**

- **E001-MALFORMED-TOKEN**: a wrong prefix, length or alphabet is refused before any
  hashing or lookup.
- **E002-REVOKED**: a revoked token is refused with its own error, a 401 for the API.
- **E003-DANGLING-TOKEN**: a token whose user is missing or is not a bot is refused.
- **E004-REVOKE-RACE**: a use recorded by a unit of work that read the token before it was
  revoked never revives it: revocation and last use write different columns.
- **E005-PREFIX-COLLISION**: two tokens with one display prefix (2^-48 per pair) make the
  second `issue` fail with a clear message; the operator tries again.
- **E006-REVOKE-TWICE**: succeeds, and keeps the first time.
- **E007-UNKNOWN-PREFIX**: exit 1, "no token has this prefix", without echoing it.
- **E008-NOT-MIGRATED**: a database without `bot_tokens` gives exit 1 and names
  `backgammon-db upgrade head`.
- **E009-STAGED-ROWS**: a unit of work reads its own tokens, revocations and uses; no other
  unit of work sees them before the commit.

**Out of Scope**

- Authenticating requests on the Bot API, `GET /api/v1/bot/me`, and the Bearer and cookie
  separation of the routes (BG-50, Q001); the SDK (BG-51); an operator page (M5, FR-316);
  renaming or retiring a bot (Q001); the Bot API's abuse limits (BG-50).

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: values and ports; the in-memory store and
  the contract suite; the table, the revision and the PostgreSQL repository; the token
  source; the use cases; the wiring and the command line; the docs.
- **Token.** `bgb_` followed by `secrets.token_urlsafe(32)`: 47 characters. The stored
  hash is the SHA-256 hex digest of the whole token; the display prefix is its first 12
  characters, 8 of them random.
- **Verification.** Hash the presented token, look the digest up through its unique index,
  re-check it with `hmac.compare_digest` (a store that matched loosely, by collation, would
  not open a token), then read the bot's user. The digest of a 256-bit secret is not
  something a caller can steer, which is why a fast hash is enough (ADR-010).

### Related ADRs

- `ADR-010 - Guest-only identity` (decisions 4 and 5: operator-issued, hashed, revocable
  tokens; the operator acts from the command line)
- `ADR-002 - Layering and package boundaries` (use cases check principals; adapters hash)
- `ADR-009 - Persistence and repository contract tests` (a table gets its revision, its
  rows join the stage)
- `ADR-005 - Real-time protocol` (Bearer tokens for bots, left to ADR-010)

### Code Quality Considerations (Coding Standards IDs)

- **General:** Y233, Y103, Y104 (token generation and hashing are a port), Y415.
- **Anti-patterns avoided:** Z200 (no secret in a log, `repr` or error), Z304 (revoked,
  malformed and dangling tokens are tested), Z113 (no rename, retire or owner), Z303 (real
  in-memory stores, a fake only to force a misbehaving store).
- **Python:** PY105 (`BotTokenId`, `TokenHash`), PY302 (frozen slotted values), PY400 to
  PY405, PY501 and PY507 (the application's own errors).

## Detailed Component Design

- **C001-VALUES**: `application/bot_tokens.py`: `BotToken` (`with_revocation(at)`,
  `with_use(at)`, `is_revoked`), `NewToken`, `IssuedToken`, `LAST_USED_GRANULARITY`.
- **C002-USE-CASES**: `application/operator_bots.py`: `RegisterBot`, `IssueBotToken`,
  `ListBots` (`BotEntry`), `RevokeBotToken`; `application/verify_bot_token.py`:
  `VerifyBotToken`.
- **C003-PORTS**: `ports.py`: `BotTokenRepository`, `TokenSource`, `UnitOfWork.bot_tokens`,
  `UserRepository.bots`, `IdSource.new_bot_token_id`.
- **C004-ERRORS**: `InvalidBotTokenError` and `RevokedBotTokenError` (both
  `AuthenticationError`), `BotTokenNotFoundError` (`NotFoundError`), `InvalidBotNameError`.
- **C005-MEMORY**: `InMemoryBotTokenRepository`; the staged tables gain the new tokens, the
  revocations and the uses, applied column by column at the commit.
- **C006-POSTGRES**: `tables.bot_tokens` (M001); `rows.token_row`, `token_of`;
  `PostgresBotTokenRepository`; `PostgresUnitOfWork._write` inserts the new tokens, then
  applies the revocations and the uses; `errors.py` maps the three keys.
- **C007-REVISION**: `migrations/versions/0004_bot_tokens.py`.
- **C008-TOKEN-SOURCE**: `infrastructure/tokens.py`: `RandomTokenSource`; and
  `RandomIdSource.new_bot_token_id`.
- **C009-WIRING**: `main.py`: `build_application(tokens=...)`, `Application.verify_bot_token`,
  `Operator`, `build_operator`, `close_operator`.
- **C010-CLI**: `bots_cli.py`: `main(argv, *, environ)` and `execute(operator, command)`;
  `backend/server/pyproject.toml` gains the script `backgammon-bots`.

**Algorithms**

- **L001-VERIFY**: malformed: refuse; `fingerprint`; `by_hash`; none or digest mismatch:
  refuse; revoked: refuse; the user is not a bot: refuse; if the last use is unknown or at
  least a minute old, `touch` and commit; return `Principal.of(user)`.
- **L002-REVOKE**: find by prefix (none: `BotTokenNotFoundError`); if not revoked yet,
  stage the revocation and commit; return the token as revoked.
- **L003-WRITE**: PostgreSQL `UPDATE bot_tokens SET revoked_at = :at WHERE id = :id AND
  revoked_at IS NULL`, and `SET last_used_at = :at WHERE id = :id AND (last_used_at IS NULL
  OR last_used_at < :at)`: both idempotent, neither writes the other's column.

## Data Model

- **M001-BOT-TOKENS**: `bot_tokens(id text PK, bot_id text NOT NULL, label text NULL,
  prefix text NOT NULL UNIQUE, token_hash text NOT NULL UNIQUE, created_at timestamptz
  NOT NULL, last_used_at timestamptz NULL, revoked_at timestamptz NULL)`. No foreign key
  (Q005). The two unique keys are `uq_bot_tokens_token_hash` and `uq_bot_tokens_prefix`.
- No existing table or column changes.

## Testing Strategy

**Unit Test Scenarios** (no database)

- **U001-VALUES**: the token values' `repr` shows no secret and no hash; `with_revocation`
  keeps the first time; `with_use` keeps the latest.
- **U002-TOKEN-SOURCE**: the format, the length, the alphabet, 256 bits of difference
  between two tokens, the display prefix, `fingerprint` of the token it made and `None`
  for every malformed text.
- **U003-REGISTER**: a bot user owned by nobody; names refused.
- **U004-ISSUE**: the secret returned once, only the hash stored; labels; refusals (no
  user, a guest, a built-in bot).
- **U005-LIST-REVOKE**: listing with and without tokens; revoking by prefix; twice;
  unknown.
- **U006-VERIFY**: the principal; each refusal; the last use throttled; a store that
  matches loosely; no secret in any message.
- **U007-CLI**: each command's output and status, in memory; the secret alone on standard
  output; the refusals; no echo of a presented argument.
- **U008-NO-HTTP**: the application holds no operator use case; no route mentions bots or
  tokens; a guest's `POST /api/v1/bots` finds no route.
- **U009-REVISION-OFFLINE**: `upgrade 0003:0004 --sql` and its downgrade.

**Integration Test Scenarios** (PostgreSQL, testcontainers)

- **I001-CONTRACT**: the token and bot queries on both stores (E004 to E006, E009).
- **I002-SCHEMA**: the keys refuse a duplicate hash, prefix and id.
- **I003-REVISION-0004**: the head, the tables, upgrade and downgrade, the schema equals
  the tables.
- **I004-CLI-OVER-POSTGRES**: `create`, `issue`, `list`, `revoke` through `main`, then
  `VerifyBotToken` accepts the token before the revocation and refuses it after, over a
  second connection (UAT-24).
- **I005-FULL-VALIDATION**: `make check`, `make docs`, `pre-commit` on the changed files.

## Risk Assessment

- **R001-PREFIX-COLLISION**: 8 random characters (48 bits) in the display prefix. Impact
  low, probability about 2^-48 per pair. Mitigation: the unique key refuses; E005.
- **R002-LAST-USE-WRITES**: a write per request would load the database. Mitigation: at
  most one write a minute per token; the contract is "last used, to the minute".
- **R003-PARALLEL-SHARED-FILES**: others edit `main.py` and the docs. Mitigation: additive
  edits, listed in the plan.
- **R004-HISTORY**: a token typed on a command line lands in a shell history. Mitigation:
  no command takes a secret as an argument; `revoke` takes the prefix, and `issue` prints
  the secret.

## Open Questions

Every question is decided for this ticket; BG-50 and BG-51 can rely on the answers.

### Q001-SCOPE
**Question:** What of the ticket's text is built here?

**Decision:** The operator's commands, the stores and the verifier. `GET /api/v1/bot/me`,
the Bearer dependency of the routes and the refusal of a Bearer token where a cookie is
expected are BG-50's: they need the Bot API's routes, and this ticket's task is to provide
the verifier the API calls. Renaming and retiring a bot are not built: a bot whose tokens
are all revoked cannot act, the name is chosen once, and a rename needs a port that nothing
else uses (Z113). `list` shows each bot and its tokens, so the operator sees which are live.

**Rationale:** the owner's brief for this ticket; the verifier already gives BG-50 its 401s.

**Impact:** BG-50 adds `GET /api/v1/bot/me` and the Bearer dependency over
`Application.verify_bot_token`; the ticket's AC 4 (the route), 6 and 7 move there.

### Q002-TOKEN-FORMAT
**Question:** What does a token look like?

**Decision:** `bgb_` plus 43 URL-safe base64 characters of 32 random bytes, 47 characters
in all. The display prefix is the first 12 (`bgb_` and 8 random characters): the
operator reads it in `list` and gives it to `revoke`.

**Rationale:** the fixed prefix is what secret scanners look for; 8 shown characters leave
208 bits unknown; a longer display prefix would not make the operator's job easier.

**Impact:** BG-51's SDK sends it as `Authorization: Bearer bgb_...`.

### Q003-HASH-AND-PORT
**Question:** How is a token hashed, and where?

**Decision:** SHA-256 of the whole token, as 64 lower-case hex characters, no salt and no
pepper (ADR-010: a fast hash suits a high-entropy secret). Generation and hashing are the
port `TokenSource`, implemented in `infrastructure/tokens.py` (ADR-010, Y104); the
application draws no randomness.

**Rationale:** a salt would stop the lookup by digest, which is the point; a pepper from
the environment adds a secret to keep for no threat the table's leak alone poses.

**Impact:** a keyed hash can replace the adapter without touching a use case.

### Q004-VERIFY
**Question:** How is a token checked, and what does a use cost?

**Decision:** L001: the digest is looked up through its unique index, then compared again
with `hmac.compare_digest`, so that no store can open a token on a loose match; a text that
is not shaped like a token is refused unhashed. Unknown, malformed and dangling tokens give
`InvalidBotTokenError`, a revoked one `RevokedBotTokenError`; both are authentication
errors, and no message holds a secret. The last use is recorded at most once a minute.

**Rationale:** constant-time comparison where it can matter; a write per request would
cost the Bot API more than the operator's "last used" is worth.

**Impact:** BG-50 maps both errors to 401, and may log which one it was, not the token.

### Q005-NO-FOREIGN-KEY
**Question:** Does `bot_tokens.bot_id` reference `users`?

**Decision:** No. BG-35's Q006 holds: the store enforces only what the ports promise.
`IssueBotToken` reads the bot first, and the verifier refuses a token whose user is gone.

**Rationale:** the in-memory store would need the same rule and the same error, and a
dangling token opens nothing.

**Impact:** none for the callers.

### Q006-BUILT-IN-BOTS
**Question:** What keeps a token from being issued to the Random bot?

**Decision:** The composition root hands `IssueBotToken` and `ListBots` the ids of the
built-in bots (`built_in_bots`), and `IssueBotToken` refuses them: built-in bots act inside
the server and hold no token (ADR-010). `list` shows them, marked.

**Rationale:** both kinds are users of kind bot owned by nobody, so only the server knows
which it seeds; a table of outside bots would be a second source of truth.

**Impact:** a new built-in bot is covered by adding it to `built_in_bots`.

### Q007-COMMAND-LINE
**Question:** Which command, and how does it talk?

**Decision:** A console script of its own, `backgammon-bots` (`backgammon-db` stays
Alembic's): `create NAME`, `issue BOT [--label LABEL]`, `list`, `revoke PREFIX`; `BOT` is
the id `create` and `list` print. `issue` writes the token alone on standard output and its
advice on standard error, so `TOKEN=$(backgammon-bots issue ID)` works; every other
command writes to standard output. Errors go to standard error as `backgammon-bots: ...`
with status 1; usage mistakes give 2.

**Rationale:** one command per operator action; ids, not names, because names are not
unique; the split keeps scripts and terminals both happy.

**Impact:** the docs show `make db-up` locally and `docker compose exec app backgammon-bots
...` in the Compose stack.

### Q008-WIRING
**Question:** Where are the operator's use cases wired?

**Decision:** In `main.py`, as `Operator` and `build_operator`, apart from `Application`.
`bots_cli.py` imports `main`, never an adapter, so the import contracts stay as they are.
`Application` gains only `verify_bot_token`, and `build_application` an optional `tokens`.

**Rationale:** only the composition root may import adapters; keeping the operator out of
`Application` is what keeps `create_api` from ever receiving them (S004).

**Impact:** a test checks that `Application` holds no operator use case.

### Q009-REVOKE-BY-PREFIX
**Question:** How does the operator name the token to revoke?

**Decision:** By its stored display prefix, exactly: it is unique (a key), non-secret and
what `list` shows. A longer argument is refused without being echoed, so a pasted token
never reaches a terminal or a log.

**Rationale:** the operator needs a handle for a token whose secret is gone.

**Impact:** none.

### Q010-NAMES
**Question:** What may a bot's name or a token's label be?

**Decision:** Stripped text of 1 to 64 printable characters (the wire's display-name
bound); an empty label is no label. Names are not unique.

**Rationale:** the name travels on the wire as a display name.

**Impact:** `InvalidBotNameError`.

### Q011-DEVELOPMENT-WITHOUT-A-DATABASE
**Question:** Does development without a database get a token another way?

**Decision:** No. The in-memory store lives inside the server's process, so no command can
reach it, and a token from an environment variable or a seeded user would be a second
credential path to guard. A developer runs `make db-up` and `make db-migrate`, as for
BG-36.

**Rationale:** one path, which the tests exercise.

**Impact:** BG-51's runs use real tokens from a database.

### Q012-BOT-LISTING-PORT
**Question:** How does `list` find bots that hold no token yet?

**Decision:** `UserRepository.bots()`: the users of kind bot, oldest first by creation
time and id; both stores implement it and the contract suite checks it.

**Rationale:** the alternative, listing only through tokens, hides a bot until its first
token.

**Impact:** none.
