import { ZodError } from "zod";

import { describeErrorCode } from "./error-messages";
import type { ErrorCode } from "./generated/types.gen";
import { zErrorResponse } from "./generated/zod.gen";
import { parseWire } from "./wire";

/** Why a REST call failed. */
export type ApiFailure =
  /** The server refused it, with an `ErrorResponse`. */
  | { readonly kind: "refused"; readonly code: ErrorCode; readonly message: string }
  /** No answer came from the API: the network failed, or something else answered. */
  | { readonly kind: "unreachable" }
  /** The answer was not what the contract describes. */
  | { readonly kind: "invalid-response" };

function messageOf(failure: ApiFailure): string {
  switch (failure.kind) {
    case "refused":
      return `${failure.code}: ${failure.message}`;
    case "unreachable":
      return "The API could not be reached.";
    case "invalid-response":
      return "The API's answer could not be read.";
  }
}

/** A failed REST call (TY401): every REST helper of `src/shared/api` throws only this. */
export class ApiError extends Error {
  /** Why the call failed. */
  readonly failure: ApiFailure;

  constructor(failure: ApiFailure, options?: ErrorOptions) {
    super(messageOf(failure), options);
    this.name = "ApiError";
    this.failure = failure;
  }
}

/**
 * Turns whatever a call of the generated client threw into an {@link ApiError}. The
 * client throws the error body as it came, so the body is parsed with the contract's
 * `ErrorResponse` schema before its code is trusted (TY405).
 *
 * @param error - What the call threw.
 * @returns The same error if it is an `ApiError`; `refused` for a valid error body;
 *   `invalid-response` for a `ZodError` (the response validator) or a `RangeError` (a
 *   mapper); `unreachable` for anything else, such as a failed `fetch` or a proxy's page.
 */
export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) {
    return error;
  }
  if (error instanceof ZodError || error instanceof RangeError) {
    return new ApiError({ kind: "invalid-response" }, { cause: error });
  }
  const body = parseWire(zErrorResponse, error);
  if (body.ok) {
    return new ApiError({
      kind: "refused",
      code: body.value.code,
      message: body.value.message,
    });
  }
  return new ApiError({ kind: "unreachable" }, { cause: error });
}

/**
 * Says what went wrong, for the player.
 *
 * @param error - A failed call.
 * @returns One sentence or two.
 */
export function describeApiError(error: ApiError): string {
  const { failure } = error;
  switch (failure.kind) {
    case "refused":
      return describeErrorCode(failure.code);
    case "unreachable":
      return "Can't reach the server. Check that it is running, then try again.";
    case "invalid-response":
      return "The server answered with something this page can't read. Reload the page.";
  }
}
