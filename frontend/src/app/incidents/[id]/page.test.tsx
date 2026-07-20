import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import IncidentDetailPage from "./page";

vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ accessToken: "token" }),
}));
vi.mock("@/hooks/use-current-user", () => ({
  useCurrentUser: () => ({ data: { role: "admin" } }),
}));
vi.mock("next/navigation", () => ({ useParams: () => ({ id: "i1" }) }));
vi.mock("@/lib/incidents-api", () => ({
  transitionIncident: vi.fn(),
  getIncident: vi.fn().mockResolvedValue({
    id: "i1",
    number: 7,
    title: "Gateway errors",
    description: "Elevated failures",
    severity: "sev2",
    status: "investigating",
    impact: "Public requests failed",
    commanderUserId: null,
    startedAt: "2026-07-13T03:00:00Z",
    detectedAt: "2026-07-13T03:01:00Z",
    version: 1,
    affectedServices: [
      {
        impact: "Traffic errors",
        service: {
          id: "s1",
          name: "API Gateway",
          owningTeam: { name: "Platform" },
        },
      },
    ],
  }),
}));
vi.mock("@/lib/investigation-api", () => ({
  listTimeline: vi.fn().mockResolvedValue([
    {
      id: "t1",
      kind: "decision",
      message: "Pause deploys",
      occurredAt: "2026-07-13T03:02:00Z",
      actorDisplayName: "Operator",
      metadata: {},
    },
  ]),
  listEvidence: vi.fn().mockResolvedValue([
    {
      id: "e1",
      sourceType: "log",
      title: "Gateway log sample",
      content: "Connection reset",
      occurredAt: null,
      createdAt: "2026-07-13T03:03:00Z",
      createdByDisplayName: "Operator",
      service: null,
      externalUrl: null,
    },
  ]),
  addTimelineEvent: vi.fn(),
  addEvidence: vi.fn(),
}));
vi.mock("@/lib/knowledge-api", () => ({
  listRunbooks: vi.fn().mockResolvedValue({
    total: 1,
    offset: 0,
    limit: 100,
    items: [
      {
        id: "r1",
        title: "Gateway 5xx Response",
        summary: "Restore gateway traffic",
        version: 2,
        service: { id: "s1", name: "API Gateway" },
      },
    ],
  }),
  listRelatedIncidents: vi.fn().mockResolvedValue([
    {
      id: "link1",
      relationshipType: "similar",
      note: "Same gateway failure mode",
      relatedIncident: {
        id: "i2",
        number: 4,
        title: "Previous gateway errors",
      },
    },
  ]),
  createRelatedIncident: vi.fn(),
}));
vi.mock("@/lib/ai-api", () => ({
  listArtifacts: vi.fn().mockResolvedValue([
    {
      id: "a2",
      title: "Accepted AI investigation briefing",
      version: 2,
      createdAt: "2026-07-13T04:00:00Z",
      acceptedByDisplayName: "Operator",
      acceptedGenerationId: "g2",
      content: { executiveSummary: "Newest accepted briefing" },
    },
    {
      id: "a1",
      title: "Accepted AI investigation briefing",
      version: 1,
      createdAt: "2026-07-13T03:00:00Z",
      acceptedByDisplayName: "Operator",
      acceptedGenerationId: "g1",
      content: { executiveSummary: "Older accepted briefing" },
    },
  ]),
  requestBriefing: vi.fn(),
  getGeneration: vi.fn(),
  cancelGeneration: vi.fn(),
  acceptGeneration: vi.fn(),
}));

test("renders the investigation timeline, evidence, and lifecycle action", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <IncidentDetailPage />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("Gateway errors")).toBeInTheDocument();
  expect(screen.getAllByText("API Gateway").length).toBeGreaterThan(0);
  expect(
    screen.getByRole("button", { name: "Mark mitigated" }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: "Search related knowledge" }),
  ).toHaveAttribute("href", "/search?incidentId=i1&mode=semantic");
  expect(await screen.findByText("Pause deploys")).toBeInTheDocument();
  expect(await screen.findByText("Gateway log sample")).toBeInTheDocument();
  expect(await screen.findByText("Gateway 5xx Response")).toBeInTheDocument();
  expect(
    await screen.findByText("Previous gateway errors"),
  ).toBeInTheDocument();
  expect(screen.getByText("AI investigation briefing")).toBeInTheDocument();
  expect(
    screen.getByRole("navigation", { name: "Incident workspace sections" }),
  ).toBeInTheDocument();
  expect(await screen.findByText("Newest accepted")).toBeInTheDocument();
  expect(screen.getAllByText(/Version 1/).length).toBeGreaterThan(0);
  expect(
    screen.getByRole("button", { name: "Generate briefing" }),
  ).toBeInTheDocument();
});
