# Security policy

## Supported versions

Only the `main` branch is supported. There are no released versions yet.

## Reporting a vulnerability

Please **do not open a public issue** for a security problem.

Report it privately through GitHub instead: open the repository's **Security** tab, then choose **Report a vulnerability**. Include:

- what is affected (a file, an endpoint or a feature);
- how to reproduce it;
- what impact you expect.

You should get an acknowledgement within a week. Fixes are released on `main` and credited in the advisory unless you prefer to stay anonymous.

## Scope notes

- **Secrets.** The server reads secrets, such as the Anthropic API key and the database URL, from environment variables. They are never committed. If you find a secret in the history, report it as above.
- **Bot API tokens.** Tokens are stored hashed and can be revoked by the operator. A leaked token only grants that bot's seat.
- **Guest sessions.** A guest is known only by the `bg_session` cookie, which is the key to the history and the replays of its own matches, so the server hardens it (ADR-010):
  - the database stores the SHA-256 hash of the session id, never the id, so a leaked table or backup opens no session, and the id is never logged;
  - a session slides while it is in use (30 days from its last use by default) and is never revived once it has expired;
  - a `POST`, `PUT`, `PATCH` or `DELETE` that relies on the cookie is refused unless its `Origin` is on `BG_ALLOWED_ORIGINS`, as the match socket's handshake already requires, so a hostile page cannot act with a visitor's cookie or replace it; a deployment must list its own origin there;
  - guest creation is limited per client address (behind a reverse proxy, set uvicorn's `FORWARDED_ALLOW_IPS` so that the address is the visitor's), and the cookie routes and match starts are limited per guest;
  - the operator removes the guests that never played with `backgammon-guests clean-up`; a guest with a match is never removed.

  There are no accounts and no passwords, and a guest's history cannot be moved to another browser: clearing the cookie starts over.
