import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import SemanticIndexPage from "./page";

vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ accessToken: "token" }),
}));
vi.mock("@/hooks/use-current-user", () => ({
  useCurrentUser: () => ({ data: { role: "admin" } }),
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }) }));
vi.mock("@/lib/semantic-index-api", () => ({
  retrySemanticIndex: vi.fn(),
  getSemanticIndex: vi.fn().mockResolvedValue({
    rebuildStatus: "idle",
    total: 1,
    offset: 0,
    limit: 100,
    summaries: [
      { entityType: "runbook", total: 1, indexed: 1, pending: 0, failed: 0 },
    ],
    items: [
      {
        id: "index-1",
        entityType: "runbook",
        entityId: "runbook-1",
        status: "indexed",
        embeddingVersion: "deterministic-v1",
        indexedPoints: 2,
        lastIndexedAt: "2026-07-15T12:00:00Z",
        lastError: null,
      },
    ],
  }),
}));

test("renders semantic projection counts and indexing state", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SemanticIndexPage />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("Semantic Index")).toBeInTheDocument();
  expect(screen.getAllByText("runbook").length).toBeGreaterThan(0);
  expect(screen.getByText("deterministic-v1")).toBeInTheDocument();
  expect(screen.getByText("2 points")).toBeInTheDocument();
});
