import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import ServiceDetailPage from "./page";

vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ accessToken: "token" }),
}));
vi.mock("next/navigation", () => ({ useParams: () => ({ id: "service-1" }) }));
vi.mock("@/lib/service-catalog-api", () => ({
  getService: vi.fn().mockResolvedValue({
    id: "service-1",
    name: "API Gateway",
    slug: "api-gateway",
    description: "Public traffic routing",
    tier: "tier_1",
    lifecycleStatus: "production",
    repositoryUrl: "https://github.com/example/api-gateway",
    runbookUrl: "https://runbooks.example.local/api-gateway",
    owningTeam: {
      id: "team-1",
      name: "Platform Engineering",
      description: "Runtime ownership",
    },
  }),
}));

test("renders service ownership, links, and incident placeholder", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ServiceDetailPage />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("API Gateway")).toBeInTheDocument();
  expect(screen.getByText("Platform Engineering")).toBeInTheDocument();
  expect(
    screen.getByText("Incidents will appear in Phase 3C"),
  ).toBeInTheDocument();
  expect(screen.getByText("Repository").closest("a")).toHaveAttribute(
    "href",
    "https://github.com/example/api-gateway",
  );
});
