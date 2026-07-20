import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import ServicesPage from "./page";

vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ accessToken: "token" }),
}));
vi.mock("@/hooks/use-current-user", () => ({
  useCurrentUser: () => ({ data: { role: "admin" } }),
}));
vi.mock("@/lib/service-catalog-api", () => ({
  listTeams: vi.fn().mockResolvedValue([]),
  createService: vi.fn(),
  listServices: vi.fn().mockResolvedValue({
    total: 1,
    offset: 0,
    limit: 50,
    items: [
      {
        id: "service-1",
        name: "API Gateway",
        slug: "api-gateway",
        description: "Public traffic routing",
        tier: "tier_1",
        lifecycleStatus: "production",
        owningTeam: { id: "team-1", name: "Platform Engineering" },
      },
    ],
  }),
}));

test("renders catalog services and admin creation action", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ServicesPage />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("API Gateway")).toBeInTheDocument();
  expect(screen.getByText("Platform Engineering")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Add service" }),
  ).toBeInTheDocument();
});
