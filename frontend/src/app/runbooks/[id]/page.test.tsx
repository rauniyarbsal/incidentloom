import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import RunbookDetailPage from "./page";

vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ accessToken: "token" }),
}));
vi.mock("@/hooks/use-current-user", () => ({
  useCurrentUser: () => ({ data: { role: "admin" } }),
}));
vi.mock("next/navigation", () => ({ useParams: () => ({ id: "r1" }) }));
vi.mock("@/lib/service-catalog-api", () => ({ listServices: vi.fn() }));
vi.mock("@/lib/knowledge-api", () => ({
  updateRunbook: vi.fn(),
  getRunbook: vi.fn().mockResolvedValue({
    id: "r1",
    title: "Gateway 5xx Response",
    slug: "gateway-5xx-response",
    summary: "Restore gateway traffic",
    body: "## Investigate\nCompare the latest policy.",
    version: 2,
    status: "published",
    service: { name: "API Gateway" },
    createdByDisplayName: "Local Administrator",
    updatedAt: "2026-07-13T05:00:00Z",
  }),
}));

test("renders runbook content, metadata, and admin edit action", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RunbookDetailPage />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("Gateway 5xx Response")).toBeInTheDocument();
  expect(screen.getByText(/Compare the latest policy/)).toBeInTheDocument();
  expect(screen.getByText("API Gateway")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Edit runbook" }),
  ).toBeInTheDocument();
});
