import { afterEach, describe, expect, it, vi } from "vitest";

import { copyText } from "./copy-text";
import { downloadTextFile } from "./download-text-file";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("downloadTextFile", () => {
  it("clicks a link to an object URL that holds the text, then lets the URL go", async () => {
    const created: Blob[] = [];
    vi.spyOn(URL, "createObjectURL").mockImplementation((blob) => {
      if (blob instanceof Blob) {
        created.push(blob);
      }
      return "blob:test-url";
    });
    const revoke = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    const clicked: { href: string; download: string; connected: boolean }[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      clicked.push({
        href: this.href,
        download: this.download,
        connected: this.isConnected,
      });
    });

    downloadTextFile("night.theme.json", '{"version":1}\n', "application/json");

    expect(clicked).toEqual([
      { href: "blob:test-url", download: "night.theme.json", connected: true },
    ]);
    expect(created).toHaveLength(1);
    expect(await created[0]?.text()).toBe('{"version":1}\n');
    expect(created[0]?.type).toBe("application/json");
    expect(revoke).toHaveBeenCalledWith("blob:test-url");
    expect(document.querySelector("a[download]")).toBeNull();
  });
});

describe("copyText", () => {
  it("writes the text to the clipboard and says it did", async () => {
    const writeText = vi.fn<(text: string) => Promise<void>>().mockResolvedValue();
    vi.stubGlobal("navigator", { clipboard: { writeText } });

    await expect(copyText("a link")).resolves.toBe(true);
    expect(writeText).toHaveBeenCalledWith("a link");
  });

  it("says it did not when the browser refuses", async () => {
    vi.stubGlobal("navigator", {
      clipboard: { writeText: vi.fn().mockRejectedValue(new DOMException("denied")) },
    });

    await expect(copyText("a link")).resolves.toBe(false);
  });

  it("says it did not when the browser has no clipboard", async () => {
    vi.stubGlobal("navigator", {});

    await expect(copyText("a link")).resolves.toBe(false);
  });
});
