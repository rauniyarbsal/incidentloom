import type {
  SearchMode,
  SearchResponse,
  SearchResultType,
} from "@/types/search";
import { authenticatedRequest } from "@/lib/auth-api";

export interface SearchFilters {
  query: string;
  type: SearchResultType | "";
  serviceId: string;
  incidentId: string;
  status: string;
  mode: SearchMode;
  fallback?: boolean;
}
export async function searchKnowledge(
  token: string,
  filters: SearchFilters,
): Promise<SearchResponse> {
  const params = new URLSearchParams({ limit: "50" });
  params.set("mode", filters.mode);
  if (filters.mode === "semantic") {
    params.set("fallback", String(filters.fallback ?? true));
  }
  if (filters.query.trim()) params.set("q", filters.query.trim());
  if (filters.type) params.set("type", filters.type);
  if (filters.serviceId) params.set("serviceId", filters.serviceId);
  if (filters.incidentId) params.set("incidentId", filters.incidentId);
  if (filters.status.trim()) params.set("status", filters.status.trim());
  return authenticatedRequest<SearchResponse>(`/search?${params}`, token, {
    errorPrefix: "Search failed",
  });
}
