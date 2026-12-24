import { type Client, createClient, createConfig } from "./generated/client";
import type { ClientOptions } from "./generated/types.gen";

/** The generated fetch client (BG-25), bound to the API's origin. */
export type ApiClient = Client;

/**
 * Creates the client every REST call goes through. Its base URL is the page's own
 * origin: in the browser the requests stay same-origin, so the HttpOnly session cookie
 * goes along and the dev server's proxy forwards `/api`; and in tests Node's `fetch`,
 * which needs absolute URLs, reaches MSW. It sets no `auth`: the browser sends the
 * cookie itself.
 *
 * @param origin - The page's origin, such as `http://localhost:3000`.
 * @returns A client for the generated SDK and Query options (`{ client }`).
 */
export function createApiClient(origin: string): ApiClient {
  return createClient(createConfig<ClientOptions>({ baseUrl: origin }));
}
