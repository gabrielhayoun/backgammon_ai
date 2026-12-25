# Spec: Guest-session hardening: hashed ids, sliding expiry, Origin checks, rate limits and clean-up

**File:** `.knowledge/artifacts/tickets/BG-52/spec.md`
**Task ID:** BG-52
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-52-guest-session-hardening`, uncommitted; Q003, Q006,
Q009, Q011, Q012 and Q013 are worth the owner's confirmation)

---

## Overview

- **Summary.** Protect the guest session now that it is the only key to a guest's history
  (ADR-010). Six things change, all behind the use cases and the ports that already exist:
  - the store keeps the SHA-256 hash of a session's id, never the id: a leaked table opens
    no session (migration `0005` hashes the rows that exist);
  - a session in use slides: it is extended to its full lifetime, at most once per interval,
    and the cookie's `Max-Age` follows;
  - an unsafe REST request that relies on the cookie (`POST`, `PUT`, `PATCH`, `DELETE`) is
    refused with 403 unless its `Origin` is on `BG_ALLOWED_ORIGINS`, through the same
    `admits_origin` the match socket uses, which closes BG-23's R006 and BG-24's R007;
  - guest creation is limited per client address, a guest's cookie calls and match starts
    per user, all through BG-50's `RateLimiter` port, and refused with 429 and
    `Retry-After`;
  - an operator command, `backgammon-guests clean-up`, removes the guests that never started
    a match and whose sessions expired long ago, and reports what it removed;
  - the `registered` user kind and the bot-owner and admin roles, which nobody can hold
    any more, leave the application, the protocol and the generated client.
- **Problem.** Until M3 a lost or replaced cookie cost a guest little. From M3 it costs a
  guest its history, yet the cookie is the raw session id in the database, expires 30 days
  after its creation whatever the guest does, can be overwritten by a cross-site form, and
  can be minted without limit; and guests that never played stay for ever.
- **Goals.** No new concept in the use cases: hashing, time and limits come through ports;
  the REST routes stay thin; every limit and period a deployment may need is a `BG_`
  setting with a safe default; nothing a guest's history or a replay needs is ever deleted;
  a real game, which sends its commands over the socket, never meets a limit.

## Success Criteria

- **S001-HASHED**: both stores keep `sha256(cookie value)` as the session's key; resolving
  a cookie hashes it first; no table, log, error or `repr` holds a cookie value (AC 1).
- **S002-MIGRATION**: revision `0005` hashes every existing row in place and downgrades;
  matches and users are untouched; the schema comparison and the migration tests cover it
  (AC 1, DoD).
- **S003-SLIDING**: a session used after `BG_SESSION_RENEWAL_HOURS` since its last
  extension is extended to `BG_SESSION_LIFETIME_DAYS` from now and the response sets the
  cookie again with that `Max-Age`; a session used sooner is untouched; an expired one is
  never revived (AC 2).
- **S004-ORIGIN**: an unsafe cookie request from a page that is not on the allowlist, or
  with `Origin: null`, is 403 `FORBIDDEN` before anything else happens; one with no
  `Origin`, or an allowed one, goes through; Bearer routes are not affected (AC 3).
- **S005-LIMITS**: guest creation per client address, cookie calls and match starts per
  user: past the limit, 429 `LIMIT_REACHED` with `Retry-After`, and nothing is run (AC 4).
- **S006-CLEAN-UP**: `backgammon-guests clean-up` removes the guests with no match and no
  session that expired less than `BG_GUEST_RETENTION_DAYS` ago, with their sessions, and
  prints the counts; a guest with any match is never removed (AC 5).
- **S007-REMOVED**: `UserKind.REGISTERED`, `Role.BOT_OWNER` and `Role.ADMIN` are gone from
  the code, the protocol, `contracts/openapi.json` and the generated client (AC 6).
- **S008-CONTRACT-SUITE**: the repository contract suite covers hashed keys, extension and
  the clean-up on both backends (AC 7).
- **S009-DOCUMENTED**: the REST page, the handshake page, the protocol overview,
  `SECURITY.md`, `architecture.md` and `AGENTS.md` (settings); `make check`, `make docs`
  and `pre-commit` green; the server and protocol packages stay at 100% line and branch
  coverage; a manual run with curl and a browser.

## Requirements Analysis

**Functional Requirements**

- **F001-SESSION-VALUES**: `Session` keeps `token_hash: TokenHash` (never in a `repr`) in
  place of `id`; `SessionPolicy(lifetime, renewal)` with `is_due(session, now)` and
  `expiry_from(now)`; `SessionGrant(secret, max_age)`, what a cookie carries after a
  session starts or slides; `ResolvedSession(principal, grant)`; `RemovedGuests(guests,
  sessions)`.
- **F002-PORTS**: `SessionHasher.fingerprint(session_id) -> TokenHash`; `SessionRepository`
  `get(token_hash)`, `add(session)` and `extend(token_hash, expires_at=)`;
  `UserRepository.remove_idle_guests(session_expired_before=) -> RemovedGuests`.
- **F003-CREATE-GUEST**: `CreateGuest` makes the session id with the id source, stores its
  hash, and returns the guest, its stored session and a `SessionGrant` whose `max_age` is the
  policy's lifetime.
- **F004-RESOLVE**: `ResolvePrincipal.execute(session_id)` is unchanged for its callers (the
  match socket): it hashes, reads, compares the digests in constant time and refuses
  unknown and expired sessions. `execute_and_renew(session_id)` also slides a session that
  `SessionPolicy.is_due` and returns the `ResolvedSession`, whose grant is set only when it
  slid (Q004).
- **F005-ORIGIN-GUARD**: a router-level dependency refuses the unsafe methods whose `Origin`
  `admits_origin` does not admit, with `OriginNotAllowedError`, a `PermissionDeniedError`,
  so `refusal_for` answers 403 `FORBIDDEN` (Q006). The cookie routers carry it; the Bot API
  and the health check do not.
- **F006-COOKIE-DEPENDENCIES**: `principal_dependency` and `optional_principal_dependency`
  resolve and renew the session, count the call against the user's rate, and leave the
  grant on the request for the renewal middleware (Q005, Q008).
- **F007-RENEWAL-MIDDLEWARE**: a pure ASGI middleware appends `Set-Cookie` to the response
  of a request that left a grant, for every cookie route at once (Q005).
- **F008-GUEST-RATE**: `POST /api/v1/guest-sessions` counts a creation against the client's
  address only when it would create a guest (Q007, Q008).
- **F009-MATCH-RATE**: `POST /api/v1/matches` counts a start against the user (Q008).
- **F010-CLEAN-UP**: `CleanUpGuests.execute()` removes the idle guests and their sessions in
  one unit of work and returns a `CleanUpReport(guests, sessions, cutoff)`; the command
  `backgammon-guests clean-up` prints it (Q009, Q010).
- **F011-SETTINGS**: `BG_SESSION_LIFETIME_DAYS`, `BG_SESSION_RENEWAL_HOURS`,
  `BG_GUEST_RETENTION_DAYS` and `BG_GUEST_SESSIONS_PER_HOUR`, validated at start-up (Q013).
- **F012-REMOVALS**: the three account leftovers, and what only they used: the admin branch of
  `require_reader` goes, and `Principal.is_human` now means a guest (Q011).
- **F013-WIRING**: `build_application` takes the settings, builds the hasher, the policy and
  the three limiters; `create_api` takes the allowlist and the limiters; `build_operator`
  builds the clean-up (Q014).

**Non-Functional Requirements**

- **N001-LAYERING**: the application imports no framework, protocol model or adapter and
  draws no randomness; hashing and limiting come through ports; `api/` imports no adapter;
  the import contracts are unchanged.
- **N002-NO-SECRETS**: a session id is read from the cookie only, hashed at once, kept in
  memory as long as the request, and never logged, put in a message, a `repr` or a URL;
  digests are compared with `hmac.compare_digest`.
- **N003-ONE-WRITE-A-DAY**: sliding costs at most one write per session per renewal
  interval; a request inside the interval writes nothing.
- **N004-COVERAGE**: the server and protocol packages stay at 100% line and branch coverage.
- **N005-NO-PACKAGE**: nothing is added to `pyproject.toml`'s dependencies or `uv.lock`; the
  new command is a script entry of the server package.
- **N006-MIGRATION-SAFETY**: the migration upgrades and downgrades on an empty database and
  on one that holds guests, sessions and matches; nothing that is not a session changes.

**Edge Cases**

- **E001-NO-ORIGIN**: an unsafe request without `Origin` (curl, a script, a test client) is
  admitted: it is not a browser, so it cannot ride on a visitor's cookie.
- **E002-NULL-ORIGIN**: `Origin: null` is refused, as it is on the socket: a sandboxed
  frame, a `data:` page or a redirect chain sends it, and so does a same-origin request of
  a page under `Referrer-Policy: no-referrer`, which this app never sets (Q006).
- **E003-SAFE-METHODS**: `GET`, `HEAD` and `OPTIONS` are never checked.
- **E004-CROSS-SITE-GUEST**: a cross-site `POST /guest-sessions` is 403 and creates nothing,
  so it can no longer replace a guest's cookie (R006).
- **E005-EXPIRED-NOT-REVIVED**: a session expired by one second is refused and not renewed;
  `POST /guest-sessions` with it creates a new guest and a new cookie.
- **E006-RENEWAL-EDGE**: a session is due exactly `renewal` after its last extension, not a
  moment before; two concurrent requests that both find it due extend it once to the same
  time (the later expiry wins, never earlier).
- **E007-RENEWAL-ONCE-PER-REQUEST**: a request that renews sets one cookie, whether its
  route authenticates once or twice.
- **E008-SOCKET-NO-RENEWAL**: the match socket's handshake never slides a session: it
  cannot set the cookie, and a session that slid without its cookie would outlive the
  cookie that carries it (Q004).
- **E009-LIMIT-ORDER**: the origin comes first, then the session, then the limit: a refused
  request neither reads the store nor counts.
- **E010-UNKNOWN-ADDRESS**: a request with no client address (a Unix socket) shares one key.
- **E011-IPV6**: the addresses of one IPv6 `/64` share a key (Q007).
- **E012-GUEST-WITH-MATCH**: a guest with one match, however old its sessions, is kept with
  its user, its matches and its history rows; only its expired sessions stay as they are.
- **E013-LIVE-SESSION**: a guest with any session that has not expired, or expired within
  the retention, is kept.
- **E014-RETENTION-EDGE**: a session that expired exactly `retention` ago still counts as
  recent; one second earlier, it does not.
- **E015-NO-DATABASE**: `backgammon-guests` without `BG_DATABASE_URL` refuses, as
  `backgammon-bots` does.
- **E016-DOWNGRADE**: the downgrade deletes the sessions, because a hash must never become
  a usable session id (Q003).

**Out of Scope**

- Limits on the sockets (BG-24's bounded queue and frame size stand), rate limits shared by
  several server instances, a `__Host-` cookie prefix (ADR-010), a recovery code, and the
  guest's own "delete my history" (no feature asks for it).
- A retention policy for matches and for the unfinished matches of guests that are gone
  (Q009, R004).
- Dropping `users.owner_id`: nothing sets it, but ADR-010 did not list it, and a column
  that is always null costs nothing (Q011).

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: the application's values, ports and use
  cases over the in-memory store; the contract suite on both stores; the adapters and the
  migration; the API's guards, middleware and routes; the composition root, the settings
  and the command; the contract and the browser's generated client; the docs; a manual run.
- **Hash where the secret enters.** The only code that sees a cookie value is the
  dependency that reads it and the use case that hashes it through a port; the store sees
  the hash only. A secret scanner has nothing to find in a database dump.
- **The use cases do not know HTTP.** The Origin check, the client address, the cookie and
  the 429 are delivery; the periods, the hashing and the clean-up rule are the application's.
- **Integration points.** `backgammon_protocol` (`vocabulary.py`); the server's
  `application/` (`identity.py`, `ids.py`, `errors.py`, `ports.py`, `access.py`,
  `create_guest.py`, `resolve_principal.py`, new `clean_up_guests.py`), `infrastructure/`
  (`tokens.py`, `memory.py`, `settings.py`, `postgres/` tables, rows, stage, repositories,
  unit of work, migration `0005`), `api/` (`sessions.py`, `origins.py`, `identity.py`,
  `matches.py`, `history.py`, `bearer.py`, `app.py`, new `limits.py` and `renewal.py`),
  `main.py`, new `guests_cli.py`, `pyproject.toml`'s script table; `contracts/`; the
  browser's generated client.

### Related ADRs

- `ADR-010 - Guest-only identity` (the hardening it decides, point 3; the removal, point 6)
- `ADR-009 - Persistence and contract tests` (the stores, the migrations, the contract suite)
- `ADR-005 - Real-time protocol` (the cookie the sockets reuse; one instance, so in-process
  limits)
- `ADR-002`, `ADR-006` (layers; the contract is generated)

### Code Quality Considerations (Coding Standards IDs)

- **General:** Y100 (one module per concern), Y101, Y102 (use cases decide, adapters
  hash, limit and write the cookie), Y103, Y104 (hashing and limiting are ports), Y222 (one
  command, one unit of work), Y406, Y414 (Hypothesis on the sliding rule and the clean-up),
  Y415.
- **Anti-patterns avoided:** Z113 (no role, kind or column kept for later, but `owner_id`:
  Q011), Z200 (no secret in a log, message or `repr`), Z303 (the real in-memory store; the
  real hasher; fakes only for a store that must disagree), Z304 (E001 to E016).
- **Python:** PY102, PY105 (`TokenHash`, `SessionId`), PY301, PY319 (frozen slotted values),
  PY501, PY507 (`OriginNotAllowedError`), PZ113 (a sync limiter, an async store).

## Detailed Component Design

- **C001-VALUES**: `application/identity.py`: `Session`, `SessionPolicy`, `SessionGrant`,
  `ResolvedSession`, `RemovedGuests`; the enums lose their account members.
- **C002-PORTS**: `application/ports.py`: `SessionHasher`; `SessionRepository.extend`;
  `UserRepository.remove_idle_guests`.
- **C003-CREATE-GUEST**: `application/create_guest.py`: takes `hasher` and `policy`.
- **C004-RESOLVE**: `application/resolve_principal.py`: `execute`, `execute_and_renew`.
- **C005-CLEAN-UP**: `application/clean_up_guests.py`: `CleanUpGuests`, `CleanUpReport`.
- **C006-HASHER**: `infrastructure/tokens.py`: `Sha256SessionHasher`.
- **C007-MEMORY**: `infrastructure/memory.py`: sessions keyed by hash, staged extensions
  and removals, `remove_idle_guests`.
- **C008-POSTGRES**: `tables.py` (`sessions.token_hash`, `ix_sessions_user_expires`),
  `rows.py`, `stage.py`, `repositories.py`, `unit_of_work.py`, `migrations/versions/0005`.
- **C009-SETTINGS**: `infrastructure/settings.py`: the four settings (Q013).
- **C010-ORIGINS**: `api/origins.py`: `admits_origin` and `origin_dependency`.
- **C011-LIMITS**: `api/limits.py`: `admit` (raises `RateLimitedError` from a limiter's
  answer), `client_key` (Q007); `api/bearer.py`'s `count_call` uses `admit`.
- **C012-SESSIONS**: `api/sessions.py`: `SessionCookie.write(response, grant)` and
  `header(grant)`, `resolve_session`, `authenticate` (sockets), the two dependencies.
- **C013-RENEWAL**: `api/renewal.py`: `SessionRenewal`, the middleware.
- **C014-ROUTES**: `api/identity.py`, `matches.py`, `history.py`: dependencies and limiters
  injected by `create_api`; `api/app.py`: `RestUseCases` gains the three limiters,
  `create_api(allowed_origins=)`.
- **C015-WIRING**: `main.py`: `build_application(settings=)`, `Application` gains
  `guest_creations`, `session_calls` and `match_starts`; `Operator.clean_up_guests`.
- **C016-COMMAND**: `guests_cli.py`: `backgammon-guests clean-up`.

**Public interfaces**

| Method and path | What changes |
|---|---|
| `POST /api/v1/guest-sessions` | 403 `FORBIDDEN` from a page not on the allowlist; 429 `LIMIT_REACHED` with `Retry-After`; the cookie is set again when an existing session slides |
| `POST /api/v1/matches` | 403 (origin); 429 (the user's match starts) |
| `GET /api/v1/me`, `/matches/{id}`, `/me/matches`, `/matches/{id}/replay` | 429 (the user's calls); the cookie is set again when the session slides |
| the Bot API, the health check, the sockets | unchanged |
| `backgammon-guests clean-up` | new operator command; exit 0 and the counts |

**Algorithms**

- **L001-SLIDING** (`SessionPolicy`): a session is due when `expires_at - now <= lifetime -
  renewal`, which is `renewal` after its last extension (a new session counts as extended
  at its creation); an extension sets `expires_at = now + lifetime`. It is later than the
  old expiry whenever the session is due, so an extension never shortens a session, and a
  store keeps the later of two. `0 < renewal < lifetime` (a policy refuses the rest).
- **L002-RESOLVE-AND-RENEW**: hash the cookie value; read the session and its user in one
  unit of work; refuse an unknown session or a missing user, then an expired one; when the
  session is due, stage `extend` and commit; return the principal and, if it slid, a grant
  of the same secret with `max_age = lifetime`.
- **L003-ORIGIN-GUARD**: for a request whose method is `POST`, `PUT`, `PATCH` or `DELETE`,
  read `Origin`; refuse unless it is absent or is on the allowlist exactly (the form browsers
  write, which the settings canonicalise); log a warning that names the origin (`%r`) and
  not the cookie.
- **L004-COOKIE-DEPENDENCY**: check the origin (router level); read the cookie; resolve and
  renew; count the call under the user's id; keep the grant on the request; return the
  principal. The optional variant returns `None` for a missing, unknown or expired session
  and counts only a valid one.
- **L005-RENEWAL-MIDDLEWARE**: wrap `send`; on `http.response.start`, if the request's
  state holds a grant, append `Set-Cookie` with the cookie as `SessionCookie.header` writes
  it.
- **L006-GUEST-CREATION**: with no valid session, count one creation under the client's key
  (`client_key`); refused: `RateLimitedError`; else create the guest, set its cookie.
- **L007-IDLE-GUESTS** (`remove_idle_guests(cutoff)`): a guest is idle when its kind is
  guest, it holds no seat in any match, and none of its sessions expires at or after
  `cutoff`; delete its sessions, then the guest; return the counts. `cutoff = now -
  retention`.

## Data Model

- **M001-SESSIONS**: `sessions(token_hash PK, user_id, created_at, expires_at)` with
  `CHECK (expires_at > created_at)`, where `token_hash` is the 64-character lower-case
  SHA-256 of the cookie's value; the index `ix_sessions_user_expires (user_id,
  expires_at)` serves L007's "does this guest have a recent session".
- **M002-CLEAN-UP-QUERY**: "does the guest hold a seat" reads `match_history`, which has a
  row per user per match and `ix_match_history_user_started` on `user_id` first; nothing
  else needs an index. The clean-up runs on demand, on tables of one row per guest.
- **M003-MIGRATION-0005**: upgrade: rename `sessions.id` to `token_hash`, replace each value
  by `encode(sha256(convert_to(token_hash, 'UTF8')), 'hex')`, create the index. Downgrade:
  drop the index, delete every session, rename the column back (Q003).

## Testing Strategy

**Unit Test Scenarios**

- **U001-POLICY**: `SessionPolicy` validation and `is_due` at the edges; a Hypothesis
  property: an extension is always later than the expiry it replaces, and a session
  extended at `t` is due again at `t + renewal` and not before.
- **U002-HASHER**: the digest of a known value, never the value, lower-case hex, stable;
  `Session`'s `repr` shows no hash.
- **U003-CREATE-GUEST**: the stored session holds the hash, the grant the secret and the
  lifetime; two guests, two secrets; policy and hasher injected.
- **U004-RESOLVE**: valid, unknown, expired, user gone, a store that matches loosely
  (constant-time compare refuses); `execute_and_renew`: not due, due, expired, grant, the
  extension committed, concurrent renewals.
- **U005-CLEAN-UP**: the choice of guests (E012 to E014), bots never removed, the report,
  the cutoff from the clock, validation of the retention; a Hypothesis property: a random
  population of guests, sessions and matches loses exactly the idle guests.
- **U006-ORIGINS**: every method with no `Origin`, an allowed one, a foreign one and `null`.
- **U007-LIMITS**: `admit` and `client_key` (IPv4, IPv6, mapped IPv4, none).
- **U008-COOKIE**: `SessionCookie.write` and `header` from a grant; `Max-Age` rounded up.
- **U009-SETTINGS**: defaults, each variable, validation, the renewal under the lifetime.
- **U010-OPERATOR**: `backgammon-guests` output, status and refusals.

**Integration Test Scenarios** (Starlette's `TestClient`, both stores where they apply)

- **I001-CONTRACT-SUITE**: on both stores: a session reads back by hash; a hash is stored
  once; `extend` moves the expiry later, never earlier, and is read by its own unit of work
  and by others only after the commit; an unknown session cannot be extended; the clean-up
  on a population, in a unit of work that is rolled back, and committed.
- **I002-MIGRATION**: `0005` on a database that holds sessions, users and matches: the hash
  is the Python digest of the raw id, the other tables are untouched, the downgrade empties
  `sessions`; SQL text without a database; the schema comparison.
- **I003-ORIGIN**: a cross-site `POST` refused on each unsafe route, a same-site one and one
  without `Origin` accepted, a `GET` from anywhere accepted, Bot API routes unaffected.
- **I004-SLIDING**: a session used inside the interval gets no cookie; used after it, one
  cookie with `Max-Age` equal to the lifetime and the store extended; an expired one is
  401, and `POST /guest-sessions` replaces it.
- **I005-RATES**: 429 with `Retry-After` for the creations of one address (and not of
  another), for the cookie calls of a user and for its match starts; the window moves with
  the manual clock; a creation that finds a valid session is not counted as one.
- **I006-WHOLE-APP**: `create_app` over the in-memory store with the settings from the
  environment: the four settings reach the use cases; a guest plays a match through the
  socket without meeting a limit.
- **I007-COMMAND**: `backgammon-guests clean-up` over PostgreSQL.

## Risk Assessment

- **R001-ALLOWLIST-FORGOTTEN**: a deployment that does not name its own origin in
  `BG_ALLOWED_ORIGINS` now refuses every `POST` of its own page, where it refused only the
  socket. Impact medium, probability medium. Mitigation: Compose already names its origins;
  the refusal's message and the log's warning name the variable; the REST page and
  `AGENTS.md` say so.
- **R002-PROXY-ADDRESS**: behind a reverse proxy without `FORWARDED_ALLOW_IPS`, every client
  has the proxy's address and shares the creation limit. Impact medium, probability medium.
  Mitigation: documented with the setting; the limit is generous (Q008).
- **R003-LOST-COOKIE-DRIFT**: a session that slides in the store but whose cookie is not
  written again would outlive its cookie. Impact low. Mitigation: only the REST path
  slides, and it always writes the cookie it slid (Q004, E008).
- **R004-UNFINISHED-MATCHES-OF-GONE-GUESTS**: the start-up sweep resumes unfinished matches
  that wait on a built-in bot, including those of guests whose cookie is gone. Impact low
  (a session retires after ten minutes idle). Mitigation: recorded for a later retention
  ticket (Q009).
- **R005-DOWNGRADE-LOGS-GUESTS-OUT**: downgrading `0005` deletes the sessions. Impact low
  (a rollback of a release). Mitigation: documented; no match is touched (Q003).
- **R006-SHARED-FILES**: `main.py`, `api/app.py`, `identity.py` and the test harness are
  shared with BG-50 and the tickets in flight. Mitigation: additive edits where possible.

## Open Questions

Every question is decided for this ticket; BG-44, BG-45 and BG-46 can rely on the answers.

### Q001-SCOPE
**Question:** What is built beyond the ticket's acceptance criteria?

**Decision:** Per-user limits on the cookie routes and on starting a match (the ticket asks
for "other cookie routes" in its prompt, not its criteria); the `backgammon-guests` command
that the clean-up criterion names as "a command"; the renewal middleware that the cookie's
`Max-Age` needs; the `/64` grouping of IPv6 addresses (Q007).

**Rationale:** the smallest set that makes each criterion true on a real deployment.

**Impact:** C011, C013, C016.

### Q002-HASHING
**Question:** Where is a session id hashed, and what is stored?

**Decision:** The cookie's value is the id, as before; the store keeps `SHA-256(value)` in
lower-case hexadecimal, as BG-49 keeps bot tokens, as the primary key. The application
hashes through a port, `SessionHasher`, whose adapter uses `hashlib`; the id source still
makes the id. `Session.token_hash` replaces `Session.id` (and is out of the `repr`), so a
store cannot hold the id by mistake. A lookup hashes the cookie, reads by the digest, and
compares the stored and the computed digest with `hmac.compare_digest`. No shape check
precedes the hash: any text hashes, and an attacker who sends junk costs one indexed read.

**Rationale:** ADR-010: a random 256-bit token needs no slow hash, and a hash at rest makes
a leaked table useless; a port keeps `hashlib` out of the use cases (N001) and lets a keyed
hash replace it later; a typed `token_hash` is the compiler's guard against storing the id.

**Impact:** U002, U004, I001; every test that stored a session by its id.

### Q003-MIGRATION
**Question:** What happens to the raw ids that exist, and what does a downgrade do?

**Decision:** `0005` renames `sessions.id` to `token_hash` and rewrites each value as the
SHA-256 of itself, inside PostgreSQL (`sha256`, built in since 11), so no guest loses its
session: its cookie still holds the raw id, which now hashes to its row. It creates
`ix_sessions_user_expires`. It touches nothing else. The downgrade drops the index, deletes
every session and renames the column back, because the hashes cannot be turned back into
ids and a hash left in the `id` column of the older code would be a session id that a leaked
table had already opened. Guests keep their users, their matches and their history, and
lose their way in: the next visit makes a new guest. The in-memory store starts empty, so
nothing needs to migrate there.

**Rationale:** the ticket demands that no session is lost on the way up; the way down cannot
keep that promise without keeping the weakness, and a documented loss of sessions on a
rollback beats a silent hole.

**Impact:** I002, R005, the docs of the migration.

### Q004-SLIDING
**Question:** How does a session slide, how often, and which requests slide it?

**Decision:** L001: a session is extended to its full lifetime when it is used at least
`renewal` after its last extension: the lifetime is `BG_SESSION_LIFETIME_DAYS` (30) and the
interval `BG_SESSION_RENEWAL_HOURS` (24), so a guest who visits keeps its session with one
write a day, and one who stays away for the lifetime loses it. Only the REST path slides
(`execute_and_renew`): its response can set the cookie again, with `Max-Age` equal to the
lifetime, so the cookie and the session end together as they did. The match socket's
handshake reads the session (`execute`) and never slides it: a handshake that extended the
session could not rewrite the cookie, and the session would outlive the cookie that carries
it. A guest who plays only on a socket is covered all the same, because the page calls
`POST /guest-sessions` when it starts. An expired session is never revived.

**Rationale:** one write a day, whatever the traffic (N003); the cookie never lags the store
(R003); a session that expired stays expired, so a stolen old cookie does not wake up.

**Impact:** U001, U004, I004, E005, E006, E008.

### Q005-COOKIE-DELIVERY
**Question:** How does the response of a renewing request set the cookie, when the routes
return their own `Response` objects?

**Decision:** The dependency leaves the grant on the request (`request.state`), and a small
pure ASGI middleware, `SessionRenewal`, appends the `Set-Cookie` header when the response
starts. It wraps `send` only (never `receive`, which BG-50's long-poll reads to learn that
its client left) and passes websocket and lifespan scopes through. A route that creates a
guest sets its own cookie, and no request does both.

**Rationale:** FastAPI merges headers set on an injected `Response` only into responses it
builds itself, and every route here returns its own; the alternative, writing the cookie in
each route, would be a rule a new route could forget; `BaseHTTPMiddleware` runs the app in
a task of its own and wraps `receive`.

**Impact:** C013, I004, E007.

### Q006-ORIGIN
**Question:** Which requests does the Origin check cover, and how are a missing and a `null`
Origin treated?

**Decision:** Every route of the cookie routers whose method is `POST`, `PUT`, `PATCH` or
`DELETE`, through a router-level dependency, before the session is read. The test is
`admits_origin`, the match socket's: an `Origin` that is on `BG_ALLOWED_ORIGINS` exactly is
admitted, and so is a request with none; `null` and every other origin are refused with 403
`FORBIDDEN`. Bearer routes and the health check do not carry the dependency. A deployment
whose page is served from its own origin lists that origin in `BG_ALLOWED_ORIGINS`, as the
socket already needs.

**Rationale:** a browser sends `Origin` on every cross-origin request and on every unsafe
same-origin one, and no page can change or drop it, so a request without it is not a
browser's and carries no visitor's cookie; `null` is what an attacker's sandboxed frame
sends, so refusing it is the safe side (BG-24 Q004's warning concerns pages that set
`Referrer-Policy: no-referrer`, which makes a same-origin `POST` send `null`: this app sets
no such policy, and a page that wants one must not apply it here); consistency with the
socket means one allowlist and one function. The 403 is checked before the session so that a
cross-site request learns nothing and reads nothing.

**Impact:** U006, I003, R001, E001 to E004.

### Q007-CLIENT-ADDRESS
**Question:** How is a client's address read, behind a proxy included?

**Decision:** From the connection the ASGI server reports (`request.client.host`), and
nowhere else: the application never reads `X-Forwarded-For`, which any client can write.
Behind a reverse proxy, the operator tells uvicorn which proxies to trust
(`FORWARDED_ALLOW_IPS`, uvicorn's own setting, with `--proxy-headers`, on by default), and
uvicorn then replaces the client address by the forwarded one for those proxies only. An
IPv4-mapped IPv6 address counts as the IPv4 one, the addresses of one IPv6 `/64` share a
key (a single subscriber holds at least a `/64` and can pick from it at will), and a
request with no address shares the key `unknown`.

**Rationale:** the only address that cannot be forged is the one the socket says; uvicorn
already implements the trusted-proxy rule; grouping by `/64` keeps the limit meaningful for
IPv6.

**Impact:** C011, U007, R002, E010, E011.

### Q008-LIMITS
**Question:** Which limits, with which keys and values?

**Decision:**
- **Guest creation:** `BG_GUEST_SESSIONS_PER_HOUR` per client key, 120 by default. A person
  creates one guest per browser, ever; 120 an hour is the whole of a school's lab starting
  together and 2,880 a day at most from one address. The browser suite's 44 guests fit.
- **Cookie calls:** 600 a minute per user, counted for every cookie route that resolves a
  valid session, `POST /guest-sessions` with one included. A page makes a handful of REST
  calls a game (the socket carries the game), and a replay viewer pages by 250 events.
- **Match starts:** 60 an hour per user. A match against the Random bot lasts minutes.
- The last two are constants of the composition root, as BG-50's Q009 left its limits; the
  first is a setting because the browser suite and a shared network need to raise it.
Refusals are 429 `LIMIT_REACHED` with `Retry-After` in whole seconds, rounded up, from
`RateLimitedError`, as BG-50 made them; the frontend already has the sentence. A refused
call is not counted and nothing runs.

**Rationale:** what a real game never meets, and what a script meets in a second; the keys
are not secrets (an address, a user id).

**Impact:** U007, I005, F008, F009.

### Q009-EXPIRY-AND-MATCHES
**Question:** What does a guest's session expiry mean for its matches?

**Decision:** Nothing. A session ending takes away the guest's way in, not its data: the
guest's user, its matches, their logs and their history rows stay, and the clean-up never
deletes any of them. Only a guest that holds no seat in any match is removed (Q010). This
is ADR-010's "a guest with matches is kept", and PRD OQ-06's proposal. A retention policy
for matches (for example, deleting a finished match of a guest gone for a year) would be a
decision of its own, about data a replay may still need; the unfinished matches of guests
that are gone stay too, and the start-up sweep resumes those that wait on a built-in bot
(R004).

**Rationale:** the ticket's own rule, and the only safe one while the data is the project's
portfolio of replays; deleting less never breaks a history or a replay.

**Impact:** E012, I001, R004; the docs say it.

### Q010-CLEAN-UP
**Question:** What does the clean-up remove, how is it run, and what does it report?

**Decision:** `backgammon-guests clean-up` (a script of the server package, like
`backgammon-bots`, on `BG_DATABASE_URL`) runs `CleanUpGuests`: the guests of kind guest that
hold no seat in any match and none of whose sessions expired less than
`BG_GUEST_RETENTION_DAYS` ago (30 by default) or expires later, together with their
sessions, in one unit of work. It prints the counts and the cutoff; status 0 when it ran, 1
when it refused (no database, a database that is not migrated). Bots are never removed. The
operator schedules it (the Compose page shows a `docker compose run` line); nothing in the
server runs it. There is no dry run: the rule is the report's cutoff, and a guest that
`clean-up` removes could not have been used for a month.

**Rationale:** the ticket's "a command"; a second line of defence against a bug in the rule
is that a removed guest owns nothing and has no way in.

**Impact:** C005, C016, U005, I001, I007.

### Q011-REMOVED-KINDS
**Question:** What leaves the code with the accounts, and what stays?

**Decision:** `UserKind.REGISTERED`, `Role.BOT_OWNER` and `Role.ADMIN` go, with the wire's
`registered`, the admin branch of `require_reader` (a match is read by a seat's holder only,
as the REST page already says), and the tests' registered, admin and owner users. `Role`
keeps `PLAYER`, the one role every guest and bot holds. `users.owner_id` stays: nothing sets
it and ADR-010 does not list it, but it is a nullable column of a baseline revision whose
removal would need a data decision of its own; it is the one account leftover, and a later
ticket can drop it with a revision.

**Rationale:** Z113 for what the ADR names; the ADR's own list is the limit.

**Impact:** F012, S007, the tests' builders.

### Q012-PROTOCOL-VERSION
**Question:** Does `PROTOCOL_VERSION` change?

**Decision:** No, it stays 2. Removing `registered` from `UserKind` narrows a closed set that
only the server sends, and the server never sent the value (no code could create such a
user), so no message of version 2 ever carried it and a reader of version 2 reads every
message the same way. The overview's table gains the row. The new refusals use existing
codes (`FORBIDDEN`, `LIMIT_REACHED`); nothing is added to a message.

**Rationale:** the version exists for readers that pin it (BG-51's SDK pins 2): a bump would
break them for a change that none can observe.

**Impact:** the overview's table; the golden fixtures are unchanged.

### Q013-SETTINGS
**Question:** Which settings, and with which defaults?

**Decision:**

| Variable | Default | Meaning |
|---|---|---|
| `BG_SESSION_LIFETIME_DAYS` | 30 | How long a session lasts from its last extension; at least 1 |
| `BG_SESSION_RENEWAL_HOURS` | 24 | How soon after its last extension a session in use is extended again; at least 1, and under the lifetime |
| `BG_GUEST_RETENTION_DAYS` | 30 | How long after its last session expired a guest without a match is removed by the clean-up; at least 1 |
| `BG_GUEST_SESSIONS_PER_HOUR` | 120 | Guests one client address may create an hour; at least 1 |

Whole numbers with their unit in the name; an unset or empty variable takes the default, a
value that is not a whole number or is out of range is refused at start-up naming the
variable, and a renewal that is not under the lifetime is refused naming both. They are in
`AGENTS.md`'s environment section.

**Rationale:** the same shape as the settings that exist; units in names leave no doubt;
defaults are the ADR's (30 days), a day's write budget, PRD OQ-06's proposal, and Q008's.

**Impact:** U009, F011.

### Q014-WIRING
**Question:** Who builds what?

**Decision:** `build_application(settings=)` (the defaults of an empty environment unless
given) builds the `Sha256SessionHasher`, the `SessionPolicy` and the three limiters on the
application's clock; `Application` carries the limiters, which `create_api` reads through
`RestUseCases`, the way BG-50's `bot_calls` travels; `create_app` passes the allowlist to
`create_api` and adds the middleware; `build_operator(guest_retention=)` builds
`CleanUpGuests`.

**Rationale:** BG-50's pattern; the composition root is the one place that knows settings.

**Impact:** I006.

### Q015-FRONTEND
**Question:** Does the browser need a change?

**Decision:** Only the regenerated client (`UserKind` loses `registered`). The page already
renews a session the server stopped knowing (`NOT_AUTHENTICATED`), says "Too many requests:
wait a moment, then try again." for `LIMIT_REACHED` and "You are not allowed to do that." for
`FORBIDDEN`, and sends `Origin` by itself. The cookie it holds is rewritten by the server.

**Rationale:** keep the browser minimal, as the ticket asks; the existing tests cover those
sentences.

**Impact:** the generated files only.
