import { describe, expect, it } from "vitest";

import { PROTOCOL_FIXTURES } from "../../fixtures/protocol-fixtures";
import { zHelloMessage } from "./generated/zod.gen";
import { PROTOCOL_VERSION } from "./protocol-version";

describe("PROTOCOL_VERSION", () => {
  it("is the version the golden fixtures speak", () => {
    expect(PROTOCOL_VERSION).toBe(PROTOCOL_FIXTURES.protocol_version);
  });

  it("makes a hello that the generated schema accepts", () => {
    const hello = { type: "hello", protocol_version: PROTOCOL_VERSION, last_seq: 0 };

    expect(zHelloMessage.safeParse(hello).success).toBe(true);
  });

  it("is the version of the hello fixtures", () => {
    const hellos = PROTOCOL_FIXTURES.fixtures.filter((fixture) =>
      fixture.id.startsWith("hello-"),
    );

    expect(hellos.length).toBeGreaterThan(0);
    for (const hello of hellos) {
      expect(zHelloMessage.parse(hello.value).protocol_version).toBe(PROTOCOL_VERSION);
    }
  });
});
