import { expect, test } from "vitest";
import { product } from "./product";

test("centralizes the IncidentLoom product identity", () => {
  expect(product).toEqual({
    name: "IncidentLoom",
    shortName: "IncidentLoom",
    tagline: "Evidence-grounded incident investigation and operational memory.",
    description: expect.stringContaining(
      "human-reviewed investigation briefings",
    ),
  });
});
