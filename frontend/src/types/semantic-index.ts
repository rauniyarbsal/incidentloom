export type SemanticEntityType =
  | "runbook"
  | "evidence"
  | "timeline"
  | "incident"
  | "service";

export type SemanticIndexStatus = "pending" | "indexing" | "indexed" | "failed";

export interface SemanticIndexRecord {
  id: string;
  entityType: SemanticEntityType;
  entityId: string;
  status: SemanticIndexStatus;
  contentHash: string | null;
  embeddingVersion: string;
  indexedPoints: number;
  lastIndexedAt: string | null;
  lastError: string | null;
  updatedAt: string;
}

export interface SemanticIndexSummary {
  entityType: SemanticEntityType;
  total: number;
  indexed: number;
  pending: number;
  failed: number;
}

export interface SemanticIndexResponse {
  items: SemanticIndexRecord[];
  summaries: SemanticIndexSummary[];
  rebuildStatus: "idle" | "processing" | "attention";
  total: number;
  offset: number;
  limit: number;
}
