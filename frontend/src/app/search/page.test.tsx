import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { searchKnowledge } from "@/lib/search-api";
import SearchPage from "./page";

vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ accessToken: "token" }),
}));
vi.mock("@/hooks/use-current-user", () => ({
  useCurrentUser: () => ({ data: { role: "admin" } }),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams("q=rollback&mode=semantic"),
}));
vi.mock("@/lib/service-catalog-api", () => ({
  listServices: vi.fn().mockResolvedValue({ items: [] }),
}));
vi.mock("@/lib/search-api", () => ({
  searchKnowledge: vi.fn().mockResolvedValue({
    total: 3,
    offset: 0,
    limit: 50,
    retrievalMode: "semantic",
    items: [
      {
        id: "i1",
        type: "incident",
        title: "Authentication rollback",
        excerpt: "Rollback restored authentication traffic.",
        matchedField: "description",
        entityUrl: "/incidents/i1",
        retrievalMode: "semantic",
        sourceEntityId: "i1",
        citationLabel: "Incident #42",
      },
      {
        id: "r1",
        type: "runbook",
        title: "Safe rollback procedure",
        excerpt: "Use the controlled rollback sequence.",
        matchedField: "body",
        entityUrl: "/runbooks/r1",
        retrievalMode: "semantic",
        sourceEntityId: "r1",
        citationLabel: "Runbook",
      },
      {
        id: "e1",
        type: "evidence",
        title: "Rollback confirmation",
        excerpt: "Error rate recovered after rollback.",
        matchedField: "content",
        entityUrl: "/incidents/i1#evidence",
        retrievalMode: "semantic",
        sourceEntityId: "e1",
        citationLabel: "Evidence · log",
      },
    ],
  }),
}));

test("renders semantic mode and labeled results with source links", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SearchPage />
    </QueryClientProvider>,
  );

  expect(
    await screen.findByText("Authentication rollback"),
  ).toBeInTheDocument();
  expect(screen.getByText("Safe rollback procedure")).toBeInTheDocument();
  expect(screen.getByText("Rollback confirmation")).toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: /Safe rollback procedure/ }),
  ).toHaveAttribute("href", "/runbooks/r1");
  expect(
    screen.getByRole("link", { name: /Rollback confirmation/ }),
  ).toHaveAttribute("href", "/incidents/i1#evidence");
  expect(screen.getByRole("button", { name: "semantic" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(screen.getAllByText("Semantic").length).toBeGreaterThan(1);
});

test("discloses keyword fallback and links admins to index operations", async () => {
  vi.mocked(searchKnowledge).mockResolvedValueOnce({
    total: 1,
    offset: 0,
    limit: 50,
    retrievalMode: "keyword_fallback",
    items: [
      {
        id: "r1",
        type: "runbook",
        title: "Safe rollback procedure",
        excerpt: "Use the controlled rollback sequence.",
        matchedField: "body",
        entityUrl: "/runbooks/r1",
        relatedIncidentId: null,
        relatedServiceId: null,
        occurredAt: null,
        updatedAt: null,
        score: 0.5,
        retrievalMode: "keyword_fallback",
        sourceEntityId: "r1",
        citationLabel: "Runbook",
      },
    ],
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SearchPage />
    </QueryClientProvider>,
  );
  expect(
    await screen.findByText(
      "Semantic index unavailable. Showing keyword fallback results.",
    ),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: "Review Semantic Index operations" }),
  ).toHaveAttribute("href", "/operations/semantic-index");
  expect(screen.getByText("Keyword fallback")).toBeInTheDocument();
});
