import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import HealthPage from "./page";

vi.mock("@/lib/api", () => ({
  getReadiness: vi.fn().mockResolvedValue({
    status: "ok",
    service: "api",
    version: "0.1.0",
    dependencies: [{ name: "postgres", status: "up", latencyMs: 1.2 }],
  }),
}));
vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => children,
}));

test("renders dependency readiness", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <HealthPage />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("postgres")).toBeInTheDocument();
  expect(screen.getByText("API is ready")).toBeInTheDocument();
});
