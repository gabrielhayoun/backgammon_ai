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

- **Secrets.** The server reads secrets, such as the Anthropic API key and the OAuth client secrets, from environment variables. They are never committed. If you find a secret in the history, report it as above.
- **Bot API tokens.** Tokens are stored hashed and can be revoked by their owner. A leaked token only grants that bot's seat.
