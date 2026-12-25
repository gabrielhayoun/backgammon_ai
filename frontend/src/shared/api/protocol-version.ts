/**
 * The version of the wire protocol this client speaks (ADR-005). The server speaks one
 * version and refuses a `hello` that names another with `UNSUPPORTED_PROTOCOL_VERSION`,
 * then closes the socket with 4426; the contract does not generate the number, so it is
 * written here and a test keeps it equal to the golden fixtures' `protocol_version`.
 * Version 2 came with the Bot API, which added the `LIMIT_REACHED` code (BG-50).
 */
export const PROTOCOL_VERSION = 2;
