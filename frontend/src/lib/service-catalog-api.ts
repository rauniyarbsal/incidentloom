import type {
  CreateServiceInput,
  LifecycleStatus,
  Service,
  ServiceList,
  ServiceTier,
  Team,
} from "@/types/service-catalog";

const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

async function request<T>(
  path: string,
  accessToken: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const problem = (await response.json().catch(() => null)) as {
      detail?: string;
    } | null;
    throw new Error(problem?.detail ?? `Request failed (${response.status})`);
  }
  return (await response.json()) as T;
}

export function listTeams(accessToken: string): Promise<Team[]> {
  return request<Team[]>("/teams", accessToken);
}

export function listServices(
  accessToken: string,
  filters: {
    query: string;
    tier: ServiceTier | "";
    status: LifecycleStatus | "";
  },
): Promise<ServiceList> {
  const params = new URLSearchParams({ limit: "50" });
  if (filters.query.trim()) params.set("query", filters.query.trim());
  if (filters.tier) params.set("tier", filters.tier);
  if (filters.status) params.set("lifecycleStatus", filters.status);
  return request<ServiceList>(`/services?${params}`, accessToken);
}

export function getService(
  accessToken: string,
  serviceId: string,
): Promise<Service> {
  return request<Service>(`/services/${serviceId}`, accessToken);
}

export function createService(
  accessToken: string,
  input: CreateServiceInput,
): Promise<Service> {
  return request<Service>("/services", accessToken, {
    method: "POST",
    body: JSON.stringify(input),
  });
}
