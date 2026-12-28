# Security policy

## Supported versions

Only the `main` branch is supported. No version is tagged yet: the first release, 0.1.0, is drafted in `CHANGELOG.md` for the owner to tag, and from then on the latest release and `main` are supported.

## Reporting a vulnerability

Please **do not open a public issue** for a security problem.

Report it privately instead. The repository is private, and the owner has chosen to keep it so: only its collaborators can see it, so tell the owner directly. If it is ever made public, open its **Security** tab and choose **Report a vulnerability** (GitHub offers private reporting for public repositories, and the owner would turn it on). Include:

- what is affected (a file, an endpoint or a feature);
- how to reproduce it;
- what impact you expect.

You should get an acknowledgement within a week. Fixes are released on `main` and credited in the advisory unless you prefer to stay anonymous.

## Scope notes

- **Secrets.** The server reads secrets, such as the Anthropic and OpenAI API keys, the database URL and the metrics token, from environment variables. They are never committed, never logged (a redactor and a test with a canary secret keep them out of the logs) and never shown by a `repr`. If you find a secret in the history, report it as above.
- **Metrics.** `GET /metrics` is off in production; when it is on, outside development, it needs a Bearer token of at least 16 characters, and it must stay on a private network.
- **Paid models.** Claude and ChatGPT are hidden unless an operator sets their keys, and a daily budget, a kill switch and a limit on paid exhibitions cap the spend (ADR-014). A public deployment leaves the keys unset.
- **Bot API tokens.** Tokens are stored hashed and can be revoked by the operator. A leaked token only grants that bot's seat.
- **Guest sessions.** A guest is known only by the `bg_session` cookie, which is the key to the history and the replays of its own matches, so the server hardens it (ADR-010):
  - the database stores the SHA-256 hash of the session id, never the id, so a leaked table or backup opens no session, and the id is never logged;
  - a session slides while it is in use (30 days from its last use by default) and is never revived once it has expired;
  - a `POST`, `PUT`, `PATCH` or `DELETE` that relies on the cookie is refused unless its `Origin` is on `BG_ALLOWED_ORIGINS`, as the match socket's handshake already requires, so a hostile page cannot act with a visitor's cookie or replace it; a deployment must list its own origin there;
  - guest creation is limited per client address (behind a reverse proxy, set uvicorn's `FORWARDED_ALLOW_IPS` so that the address is the visitor's), and the cookie routes and match starts are limited per guest;
  - the operator removes the guests that never played with `backgammon-guests clean-up`; a guest with a match is never removed.

  There are no accounts and no passwords, and a guest's history cannot be moved to another browser: clearing the cookie starts over.
- **Dependencies.** Dependabot proposes updates, which wait 14 days after a release. The final acceptance (BG-81, 2026-12-28) audited the locked Python set with `pip-audit` and the frontend with `npm audit`: npm found nothing, and the one Python finding is Pillow 13.0.0 (CVE-2026-137940, an overflow in `ImageMath` that a crafted TIFF can trigger), a development-only dependency that composes the README's images, never in the server image, with no fixed release yet. The git history was searched for secrets and holds only placeholders and planted test canaries.
- **Public deployment.** Nothing is deployed, and nothing will be under the current decision: the platform runs on the owner's machine (ADR-016, accepted as the local-only decision on 2026-12-28). If that is ever reversed, the review on the Deployment page of the operations chapter applies first. Its open items are that the server sets no security headers (HSTS, a content security policy, `X-Content-Type-Options`, `frame-ancestors`) and that no scheduler runs the guest clean-up or prunes the arena's finished matches.
