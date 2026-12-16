import type {
  SemanticEntityType,
  SemanticIndexRecord,
  SemanticIndexResponse,
  SemanticIndexStatus,
} from "@/types/semantic-index";
import { authenticatedRequest } from "@/lib/auth-api";

function request<T>(
  token: string,
  path: string,
  init?: RequestInit,
): Promise<T> {
  return authenticatedRequest<T>(path, token, {
    ...init,
    errorPrefix: "Semantic index request failed",
  });
}

export function getSemanticIndex(
  token: string,
  filters: {
    status: SemanticIndexStatus | "";
    entityType: SemanticEntityType | "";
  },
): Promise<SemanticIndexResponse> {
  const params = new URLSearchParams({ limit: "100" });
  if (filters.status) params.set("status", filters.status);
  if (filters.entityType) params.set("entityType", filters.entityType);
  return request(token, `/operations/semantic-index?${params}`);
}

export function retrySemanticIndex(
  token: string,
  entityType: SemanticEntityType,
  entityId: string,
): Promise<SemanticIndexRecord> {
  return request(
    token,
    `/operations/semantic-index/${entityType}/${entityId}/retry`,
    {
      method: "POST",
    },
  );
}
