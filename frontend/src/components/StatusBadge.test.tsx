import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import StatusBadge from "./StatusBadge";

describe("StatusBadge", () => {
  it.each([
    ["up", "Healthy"],
    ["down", "Down"],
    ["paused", "Paused"],
    ["unknown", "Pending"],
    ["open", "Open"],
    ["resolved", "Resolved"],
  ])("renders %s as %s", (status, label) => {
    render(<StatusBadge status={status} />);
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it("falls back to pending for unrecognised values", () => {
    render(<StatusBadge status="weird" />);
    expect(screen.getByText("Pending")).toBeInTheDocument();
  });
});
