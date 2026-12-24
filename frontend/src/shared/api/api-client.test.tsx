import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";

import { createApiClient } from "./api-client";
import { ApiClientProvider } from "./ApiClientProvider";
import { definedQueryOptions } from "./query-options";
import { useApiClient } from "./use-api-client";

describe("createApiClient", () => {
  it("binds the generated client to the page's origin, with no auth", () => {
    const client = createApiClient("http://localhost:3000");

    expect(client.getConfig().baseUrl).toBe("http://localhost:3000");
    expect(client.getConfig().auth).toBeUndefined();
  });
});

describe("useApiClient", () => {
  it("returns the client of the nearest provider", () => {
    const client = createApiClient("http://localhost:3000");
    const wrapper = ({ children }: { readonly children: ReactNode }) => (
      <ApiClientProvider client={client}>{children}</ApiClientProvider>
    );

    const { result } = renderHook(() => useApiClient(), { wrapper });

    expect(result.current).toBe(client);
  });

  it("fails outside a provider", () => {
    expect(() => renderHook(() => useApiClient())).toThrow(/ApiClientProvider/);
  });
});

describe("definedQueryOptions", () => {
  it("keeps the key and the function", () => {
    const queryFn = () => Promise.resolve(4);

    expect(definedQueryOptions({ queryKey: ["four"], queryFn })).toEqual({
      queryKey: ["four"],
      queryFn,
    });
  });

  it("refuses options without a function", () => {
    expect(() => definedQueryOptions({ queryKey: ["none"] })).toThrow(TypeError);
  });
});
