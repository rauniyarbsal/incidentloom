import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import OutboxPage from "./page";

const route = vi.hoisted(() => ({ replace: vi.fn() }));
const identity = vi.hoisted((): { role: string } => ({ role: "admin" }));

vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ accessToken: "token" }),
}));
vi.mock("@/hooks/use-current-user", () => ({
  useCurrentUser: () => ({ data: { role: identity.role } }),
}));
vi.mock("next/navigation", () => ({ useRouter: () => route }));
vi.mock("@/lib/outbox-api", () => ({
  retryOutboxEvent: vi.fn(),
  listOutboxEvents: vi.fn().mockResolvedValue({
    total: 1,
    offset: 0,
    limit: 100,
    items: [
      {
        id: "event-1",
        eventType: "incident.created",
        aggregateType: "incident",
        aggregateId: "incident-1",
        status: "completed",
        attempts: 1,
        maxAttempts: 5,
        createdAt: "2026-07-15T12:00:00Z",
        completedAt: "2026-07-15T12:00:01Z",
        lastError: null,
      },
    ],
  }),
}));

test("renders the admin asynchronous pipeline view", async () => {
  identity.role = "admin";
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OutboxPage />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("incident.created")).toBeInTheDocument();
  expect(screen.getAllByText("completed").length).toBeGreaterThan(0);
  expect(screen.getByText("1 / 5")).toBeInTheDocument();
});

test("redirects a demo responder away from the admin route", async () => {
  identity.role = "responder";
  route.replace.mockClear();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OutboxPage />
    </QueryClientProvider>,
  );
  expect(
    await screen.findByText("Administrator access is required."),
  ).toBeInTheDocument();
  expect(route.replace).toHaveBeenCalledWith("/");
});
