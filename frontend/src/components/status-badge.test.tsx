import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatusBadge } from "./status-badge";

describe("StatusBadge", () => {
  it.each([
    ["sev1", "danger"],
    ["investigating", "information"],
    ["completed", "success"],
    ["dead_letter", "danger"],
    ["draft", "neutral"],
  ])("maps %s to the semantic %s tone", (value, tone) => {
    render(<StatusBadge value={value} />);
    const badge = screen.getByText(value.replaceAll("_", " "));
    expect(badge).toHaveAttribute("data-tone", tone);
  });
});
