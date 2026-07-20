import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import IncidentsPage from "./page";

vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ accessToken: "token" }),
}));
vi.mock("@/hooks/use-current-user", () => ({
  useCurrentUser: () => ({ data: { role: "responder" } }),
}));
vi.mock("@/lib/service-catalog-api", () => ({ listServices: vi.fn() }));
vi.mock("@/lib/incidents-api", () => ({
  createIncident: vi.fn(),
  listIncidents: vi.fn().mockResolvedValue({
    total: 1,
    offset: 0,
    limit: 50,
    items: [
      {
        id: "i1",
        number: 7,
        title: "Gateway errors",
        impact: "Public requests failed",
        severity: "sev2",
        status: "investigating",
      },
    ],
  }),
}));

test("renders incident list and responder creation action", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <IncidentsPage />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("Gateway errors")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Create incident" }),
  ).toBeInTheDocument();
});
