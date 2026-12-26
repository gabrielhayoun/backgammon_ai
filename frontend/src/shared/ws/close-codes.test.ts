import { describe, expect, it } from "vitest";

import { closePolicy } from "./close-codes";

describe("closePolicy", () => {
  it.each([
    {
      code: 1013,
      meaning: "the connection fell behind",
      policy: { kind: "retry-now" },
    },
    { code: 4401, meaning: "no valid session", policy: { kind: "renew-session" } },
    {
      code: 4403,
      meaning: "no seat in the match",
      policy: { kind: "stop", reason: "forbidden" },
    },
    {
      code: 4404,
      meaning: "no such match",
      policy: { kind: "stop", reason: "not-found" },
    },
    {
      code: 4426,
      meaning: "an unsupported protocol version",
      policy: { kind: "stop", reason: "outdated" },
    },
    {
      code: 4429,
      meaning: "too many watchers",
      policy: { kind: "stop", reason: "limit-reached" },
    },
    {
      code: 1009,
      meaning: "a frame too long for the server",
      policy: { kind: "stop", reason: "frame-too-large" },
    },
  ])("answers $code ($meaning) with $policy.kind", ({ code, policy }) => {
    expect(closePolicy(code)).toEqual(policy);
  });

  it.each([
    { code: 1000, meaning: "a normal close the client did not ask for" },
    { code: 1001, meaning: "going away" },
    { code: 1006, meaning: "a dropped network, or an Origin refusal" },
    { code: 1011, meaning: "a server failure" },
    { code: 1012, meaning: "the server is stopping" },
    { code: 4000, meaning: "a code this client does not know" },
  ])("retries after a backoff on $code ($meaning)", ({ code }) => {
    expect(closePolicy(code)).toEqual({ kind: "retry" });
  });
});
