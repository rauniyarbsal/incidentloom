export type AIGenerationStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";
export interface AICitation {
  id: string;
  sourceType: string;
  sourceId: string;
  citationLabel: string;
  excerpt: string;
  relevanceScore: number | null;
  entityUrl: string;
}
export interface BriefingContent {
  executiveSummary?: string;
  technicalSummary?: string;
  currentStatus?: string;
  likelyContributingFactors?: string[];
  timelineHighlights?: string[];
  evidenceSummary?: string[];
  relevantRunbooks?: string[];
  relatedIncidents?: string[];
  openQuestions?: string[];
  suggestedNextSteps?: string[];
  citations?: unknown[];
}
export interface AIGeneration {
  id: string;
  incidentId: string;
  requestedByUserId: string;
  kind: "incident_briefing";
  status: AIGenerationStatus;
  promptVersion: string;
  provider: string;
  model: string;
  inputTokenCount: number | null;
  outputTokenCount: number | null;
  latencyMs: number | null;
  draftContent: BriefingContent | null;
  warnings: string[];
  errorMessage: string | null;
  citations: AICitation[];
  createdAt: string;
  startedAt: string | null;
  completedAt: string | null;
}
export interface IncidentArtifact {
  id: string;
  incidentId: string;
  artifactType: "ai_briefing";
  title: string;
  content: BriefingContent;
  acceptedGenerationId: string | null;
  acceptedByUserId: string;
  acceptedByDisplayName: string | null;
  createdAt: string;
  updatedAt: string;
  version: number;
}
