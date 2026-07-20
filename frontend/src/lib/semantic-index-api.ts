import type {
  SemanticEntityType,
  SemanticIndexRecord,
  SemanticIndexResponse,
  SemanticIndexStatus,
} from "@/types/semantic-index";

const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

async function request<T>(
  token: string,
  path: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: { Authorization: `Bearer ${token}`, ...init?.headers },
  });
  if (!response.ok) {
    const problem = (await response.json().catch(() => null)) as {
      detail?: string;
    } | null;
    throw new Error(
      problem?.detail ?? `Semantic index request failed (${response.status})`,
    );
  }
  return (await response.json()) as T;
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
