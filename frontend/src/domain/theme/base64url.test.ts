import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { decodeBase64Url, encodeBase64Url } from "./base64url";

const text = (value: string): Uint8Array => new TextEncoder().encode(value);

// Typed arrays compare by realm in jsdom, so the tests compare plain lists.
const listOf = (bytes: Uint8Array | null): readonly number[] | null =>
  bytes === null ? null : Array.from(bytes);

describe("encodeBase64Url", () => {
  it.each([
    ["", ""],
    ["f", "Zg"],
    ["fo", "Zm8"],
    ["foo", "Zm9v"],
    ["foob", "Zm9vYg"],
    ["fooba", "Zm9vYmE"],
    ["foobar", "Zm9vYmFy"],
  ])("encodes %j as %s, without padding (RFC 4648)", (input, expected) => {
    expect(encodeBase64Url(text(input))).toBe(expected);
  });

  it("uses - and _ where base64 has + and /", () => {
    expect(encodeBase64Url(Uint8Array.of(0xfb, 0xff))).toBe("-_8");
  });
});

describe("decodeBase64Url", () => {
  it("decodes the RFC vectors and the url-safe characters", () => {
    expect(listOf(decodeBase64Url("Zm9vYmE"))).toEqual(listOf(text("fooba")));
    expect(listOf(decodeBase64Url("-_8"))).toEqual([0xfb, 0xff]);
    expect(listOf(decodeBase64Url(""))).toEqual([]);
  });

  it.each([
    ["a character base64url does not have", "Zm9v+"],
    ["a slash", "Zm9/"],
    ["padding", "Zg=="],
    ["a space", "Zm 9v"],
    ["a length of one more than a multiple of four", "Zm9vY"],
  ])("refuses %s", (_name, input) => {
    expect(decodeBase64Url(input)).toBeNull();
  });

  it("round-trips any bytes", () => {
    fc.assert(
      fc.property(fc.uint8Array({ maxLength: 300 }), (bytes) => {
        expect(listOf(decodeBase64Url(encodeBase64Url(bytes)))).toEqual(listOf(bytes));
      }),
    );
  });
});
