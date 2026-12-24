import { act, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { setPreferredColorScheme } from "../../test/match-media";
import { usePreferredColorScheme } from "./use-preferred-color-scheme";

function SchemeReport() {
  return <p>Scheme: {usePreferredColorScheme()}</p>;
}

describe("usePreferredColorScheme", () => {
  it("is light when the system prefers light", () => {
    render(<SchemeReport />);

    expect(screen.getByText("Scheme: light")).toBeInTheDocument();
  });

  it("is dark when the system prefers dark", () => {
    setPreferredColorScheme("dark");

    render(<SchemeReport />);

    expect(screen.getByText("Scheme: dark")).toBeInTheDocument();
  });

  it("follows the system when it switches, both ways", () => {
    render(<SchemeReport />);

    act(() => {
      setPreferredColorScheme("dark");
    });
    expect(screen.getByText("Scheme: dark")).toBeInTheDocument();

    act(() => {
      setPreferredColorScheme("light");
    });
    expect(screen.getByText("Scheme: light")).toBeInTheDocument();
  });
});
