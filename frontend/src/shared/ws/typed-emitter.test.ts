import { describe, expect, it } from "vitest";

import { TypedEmitter } from "./typed-emitter";

interface TestEvents {
  readonly opened: { readonly reconnect: boolean };
  readonly message: string;
}

describe("TypedEmitter", () => {
  it("gives each listener of a type its payloads, in subscription order", () => {
    const emitter = new TypedEmitter<TestEvents>();
    const heard: string[] = [];
    emitter.on("message", (text) => heard.push(`first ${text}`));
    emitter.on("message", (text) => heard.push(`second ${text}`));
    emitter.on("opened", ({ reconnect }) => heard.push(`opened ${String(reconnect)}`));

    emitter.emit("message", "a");
    emitter.emit("opened", { reconnect: true });

    expect(heard).toEqual(["first a", "second a", "opened true"]);
  });

  it("does nothing when a type has no listener", () => {
    const emitter = new TypedEmitter<TestEvents>();

    expect(() => {
      emitter.emit("message", "nobody listens");
    }).not.toThrow();
  });

  it("removes a listener with the function that on returns", () => {
    const emitter = new TypedEmitter<TestEvents>();
    const heard: string[] = [];
    const off = emitter.on("message", (text) => heard.push(text));

    emitter.emit("message", "before");
    off();
    emitter.emit("message", "after");

    expect(heard).toEqual(["before"]);
  });

  it("removes a listener when its signal aborts", () => {
    const emitter = new TypedEmitter<TestEvents>();
    const controller = new AbortController();
    const heard: string[] = [];
    emitter.on("message", (text) => heard.push(text), { signal: controller.signal });

    emitter.emit("message", "before");
    controller.abort();
    emitter.emit("message", "after");

    expect(heard).toEqual(["before"]);
  });

  it("does not add a listener whose signal has already aborted", () => {
    const emitter = new TypedEmitter<TestEvents>();
    const heard: string[] = [];

    emitter.on("message", (text) => heard.push(text), { signal: AbortSignal.abort() });
    emitter.emit("message", "ignored");

    expect(heard).toEqual([]);
  });

  it("still runs the other listeners when one removes itself during an emit", () => {
    const emitter = new TypedEmitter<TestEvents>();
    const heard: string[] = [];
    const off = emitter.on("message", (text) => {
      heard.push(`once ${text}`);
      off();
    });
    emitter.on("message", (text) => heard.push(`always ${text}`));

    emitter.emit("message", "a");
    emitter.emit("message", "b");

    expect(heard).toEqual(["once a", "always a", "always b"]);
  });
});
