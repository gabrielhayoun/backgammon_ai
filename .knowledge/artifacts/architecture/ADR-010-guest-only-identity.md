# ADR-010: Guest-only identity

**Status**: Accepted

**Date**: 2026-12-24

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-002](ADR-002-layering-and-package-boundaries.md) (use cases check principals; adapters hash and limit), [ADR-004](ADR-004-event-sourced-match-decider.md) (events name seats by user id), [ADR-005](ADR-005-real-time-protocol.md) (the cookie the sockets reuse, the Origin allowlist and the bots' Bearer tokens, whose authentication it leaves to this ADR), [ADR-008](ADR-008-theme-system.md) (themes are data, now kept in the browser), [ADR-012](ADR-012-policy-agent-split-and-process-pool.md) (built-in bots are users that act through agents); ADR-014, Claude opponent and cost controls (planned, BG-34), whose guards this ADR makes global

**Related Specs/Plans**: `.knowledge/artifacts/requirements/backgammon-platform-prd.md` (the scope change of 2026-12-24), `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md` (Decision 10), `.knowledge/artifacts/tickets/BG-21/spec.md` (Q008, Q015), `.knowledge/artifacts/tickets/BG-23/spec.md` (Q003 to Q007, Q019, R006), `.knowledge/artifacts/tickets/BG-24/spec.md` (Q004, R007), and BG-49 and BG-52 in `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-03-ACCOUNTS-PERSISTENCE.md`

## Context

The plan approved on 2026-12-23 gave people accounts in M3 and reserved this ADR for "auth and sessions": registration with an email and a password hashed with argon2id, GitHub and Google sign-in with PKCE, account emails, preferences kept on the server, the player, bot-owner and admin roles, and a guest that upgrades to an account and keeps its history. Accounts served online play: ratings, profiles, leaderboards, invitations, chat and spectating were all things people did with each other.

On 2026-12-24 the owner dropped online play between people, and user accounts with it. People play the built-in bots, or each other on one device; outside AIs still connect through the Bot API and the MCP server; matches are still stored, and a person still gets the history and the replays of their own matches.

What exists already:

- **Guest sessions** (BG-21, BG-23). A guest is a user. Its session is an opaque 256-bit id in the `bg_session` cookie (HttpOnly, SameSite=Lax, `Path=/`, host-only, Secure unless local development turns it off), valid for 30 days from its creation.
- **The match socket's Origin allowlist** (BG-24, `BG_ALLOWED_ORIGINS`), against cross-site WebSocket hijacking.
- **Principals** (BG-21 Q008): users of kind guest, registered or bot, holding the player, bot-owner or admin roles, checked inside every use case.

Several questions were left to this ADR: how socket and bot requests authenticate (ADR-005); hashing stored session ids, and sliding expiry (BG-21 Q015, BG-23); the `__Host-` cookie prefix (BG-23 Q004); an Origin check on unsafe REST requests, which would stop a cross-site form from replacing a guest's cookie (BG-23 Q019 and R006, BG-24 Q004 and R007); rate limits on guest creation, and the clean-up of guests (PRD OQ-06). With no accounts, someone must also decide which outside bots may connect, since no account can own one.

## Decision

1. **No user accounts.** Nobody registers, signs in, verifies an email or resets a password. There is no OAuth sign-in, no profile, and no preference stored on the server.
2. **People are guests.** A person is a guest user, known only by the session cookie that BG-23 built. A guest owns its matches, its history and its replays for as long as its browser keeps the cookie. Another browser, a cleared cookie or an expired session makes a new guest, and nothing links the two. Guests are never rated. Preferences and themes stay in the browser, in local storage (ADR-008's data).
3. **The guest session is hardened,** because it is now the only key to a guest's history:
   - session ids are stored as SHA-256 hashes of their 256-bit tokens, so a leaked table opens no session; a slow password hash adds nothing to a random token;
   - sessions slide: a session in use is extended to its full lifetime, so a guest who keeps coming back keeps its history; the lifetime and how often it is extended are settings, fixed in BG-52's spec;
   - unsafe requests that rely on the cookie (`POST`, `PUT`, `PATCH` and `DELETE`) are refused unless their `Origin` is on the allowlist the match socket already uses, which closes the cross-site overwrite of a guest's cookie;
   - guest creation is rate-limited per client address, inside the process (one instance, ADR-005);
   - the cookie keeps its name, `bg_session`, without the `__Host-` prefix: the prefix requires Secure, which local development over plain HTTP turns off, and it guards against sibling hosts that a single-host deployment does not have;
   - a guest that never started a match is deleted some time after its session expires, and a guest with matches is kept; BG-52's spec fixes the rule.
4. **Bots are users, with tokens the operator issues.** An outside bot is a user of kind bot, owned by nobody. Its credentials are Bearer tokens: 256 random bits behind a recognisable prefix, shown once, stored only as SHA-256 hashes, compared in constant time, and revocable at once. A request with a valid token acts as the bot's principal. Bot endpoints ignore cookies and cookie endpoints ignore Bearer tokens, so a browser can never act as a bot. Built-in bots are users seeded by the server; they act through agents and hold no token.
5. **The operator is not an account.** The operator is whoever runs the server. Operator actions, such as registering and retiring outside bots and issuing and revoking their tokens, run from the server's command line, against the server's database: being able to run commands where the server runs is the credential. No guest session and no bot token can reach them. If M5 adds an operator page, a secret from the server's environment guards it, and the page is off while the secret is unset; it is never an account.
6. **Principals are guests and bots.** Both hold the player role, and every check stays inside the use cases, the same for the browser, the bots and the MCP server (FR-205). The `registered` kind and the bot-owner and admin roles, which nobody can be granted any more, are removed from the code (BG-52).

## Rationale

- **Accounts no longer buy anything people need.** Their features were for people playing people: ratings, profiles, leaderboards, invitations and chat. A guest's history works with its cookie.
- **Accounts are the costliest part of the plan for a free, solo project:** passwords to store and protect, account takeovers to defend against, OAuth apps to register, an email provider for verification and resets that a free plan may not cover, and personal data with retention duties. Dropping them drops four tickets (BG-38 to BG-41) and three external integrations (GitHub sign-in, Google sign-in and email).
- **The guest session exists and is tested** (BG-23, BG-24), so people keep one identity, with no second path to secure.
- **The hardening follows the cookie's new weight.** While M2 kept matches in memory, a lost or replaced cookie cost a guest little. From M3 it costs a guest its history, so the cookie gets the protection an account's session would have had.
- **Operator-issued tokens keep the AI lanes open without accounts.** Outside bots and the MCP server need a credential, and with no owners, whoever runs the server decides which bots may connect. A deployment has one operator.
- **Alternatives considered:**
  - *Accounts as planned:* the richest identity, but it pays for features the new scope no longer has.
  - *Passwordless accounts, with sign-in links sent by email:* no passwords, but still an email provider and personal data.
  - *A recovery code for guests,* a secret a guest copies to carry its history to another browser: useful, but a credential to protect that no current feature needs. It can be added later, without accounts.
  - *Tokens that any guest can create for its own bots:* the Bot API would open to anyone with a cookie, and only the abuse limits would stand in the way of misuse.
  - *One operator account with a password:* an account system for one person, when the command line already shows who runs the server.

## Consequences

### Positive

- No password, email address or OAuth secret is held, and no personal data beyond random ids: guests have generated names.
- People have one identity, already built and tested, and principals shrink to guests and bots.
- The Bot API and the MCP server stay open to outside AIs, under the operator's control.
- There are fewer tables (no identities, no server-side preferences) and no OAuth or email integration.

### Negative

- A guest's history lives in one browser: there is no recovery, no move to another device and no merge, and clearing cookies starts over.
- Nothing can be limited per person. Guest creation is limited per address, and the Claude opponent's cost guards become global (an API key, a kill-switch and the operator's daily budget), so one visitor can spend a day's budget.
- Bot developers cannot serve themselves: every token goes through the operator.
- The clean-up must never delete a guest that has matches.

### Neutral

- ADR-005 stands: its session cookie, its Origin allowlist and its Bearer tokens are the ones decided here.
- The `users` table holds guests and bots; `sessions` and `bot_tokens` hold hashes only.
- If accounts ever return, a new ADR supersedes this one, and a guest can be upgraded in place, because events name seats by user id (ADR-004).

## Related Guidelines

**Guidelines (Y###, PY###) - what to follow:**

- **Y102-SEPARATION-OF-CONCERNS**: use cases decide who may act; adapters hash the tokens, keep the limits and write the cookie.
- **Y104-DEPENDENCY-INVERSION**: token generation and hashing, rate limits and the clock are ports, implemented in `infrastructure/`.
- **PY105-NEWTYPE**: session ids, token ids and user ids stay distinct types.
- **PY507-CUSTOM-EXCEPTIONS**: an unknown, expired or revoked credential raises the application's authentication error, never a library's.

**Anti-patterns (Z###) - what to avoid:**

- **Z113-SPECULATIVE-GENERALITY**: no account table, user kind or role is kept for later.
- **Z200-LEAKY-ABSTRACTION**: a token or a session id never appears in a log, an error or a URL.
- **Z304-MISSING-EDGE-CASES**: expired and revoked credentials, a missing or `null` Origin, and a guest with matches facing the clean-up are all tested.

## References

- `backend/server/src/backgammon_server/application/identity.py`, `backend/server/src/backgammon_server/api/sessions.py` and `backend/server/src/backgammon_server/api/origins.py`
- [OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
- [OWASP Cross-Site Request Forgery Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
