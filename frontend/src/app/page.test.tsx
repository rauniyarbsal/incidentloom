import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import HomePage from "./page";

vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ accessToken: "token" }),
}));
vi.mock("@/hooks/use-current-user", () => ({
  useCurrentUser: () => ({ data: { role: "admin" } }),
}));
vi.mock("@/lib/incidents-api", () => ({
  listIncidents: vi.fn().mockResolvedValue({
    items: [
      {
        id: "i1",
        number: 1,
        title:
          "Checkout API elevated error rate after gateway policy deployment",
        severity: "sev2",
        status: "investigating",
        updatedAt: "2026-07-17T01:00:00Z",
        affectedServices: [
          { service: { id: "s1", name: "Checkout API" } },
          { service: { id: "s2", name: "API Gateway" } },
        ],
      },
    ],
  }),
}));
vi.mock("@/lib/semantic-index-api", () => ({
  getSemanticIndex: vi.fn().mockResolvedValue({ rebuildStatus: "idle" }),
}));

test("renders a useful investigation overview from existing data", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <HomePage />
    </QueryClientProvider>,
  );
  expect(
    await screen.findByText(/Checkout API elevated error rate/),
  ).toBeInTheDocument();
  expect(screen.getByText("Active incidents")).toBeInTheDocument();
  expect(
    screen.getByText("Services with active incidents"),
  ).toBeInTheDocument();
  expect(await screen.findByText("Rebuild status: idle.")).toBeInTheDocument();
});
