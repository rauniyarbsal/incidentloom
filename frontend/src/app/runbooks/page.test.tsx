import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import RunbooksPage from "./page";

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
  listServices: vi.fn().mockResolvedValue({ items: [] }),
}));
vi.mock("@/lib/knowledge-api", () => ({
  createRunbook: vi.fn(),
  listRunbooks: vi.fn().mockResolvedValue({
    total: 1,
    offset: 0,
    limit: 100,
    items: [
      {
        id: "r1",
        title: "Gateway 5xx Response",
        summary: "Restore gateway traffic",
        status: "published",
        service: { name: "API Gateway" },
      },
    ],
  }),
}));

test("renders knowledge runbooks and admin creation action", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RunbooksPage />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("Gateway 5xx Response")).toBeInTheDocument();
  expect(screen.getByText("API Gateway")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Create runbook" }),
  ).toBeInTheDocument();
});
