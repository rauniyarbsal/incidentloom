export type SearchResultType =
  | "incident"
  | "service"
  | "runbook"
  | "evidence"
  | "timeline_event";
export type SearchMode = "keyword" | "semantic";
export type RetrievalMode = "keyword" | "semantic" | "keyword_fallback";
export interface SearchResult {
  id: string;
  type: SearchResultType;
  title: string;
  excerpt: string;
  matchedField: string;
  entityUrl: string;
  relatedIncidentId: string | null;
  relatedServiceId: string | null;
  occurredAt: string | null;
  updatedAt: string | null;
  score: number;
  retrievalMode: RetrievalMode;
  sourceEntityId: string;
  citationLabel: string | null;
}
export interface SearchResponse {
  items: SearchResult[];
  retrievalMode: RetrievalMode;
  total: number;
  offset: number;
  limit: number;
}
