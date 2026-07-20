import type {
  OutboxEvent,
  OutboxListResponse,
  OutboxStatus,
} from "@/types/outbox";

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
      problem?.detail ?? `Operations request failed (${response.status})`,
    );
  }
  return (await response.json()) as T;
}

export function listOutboxEvents(
  token: string,
  filters: { status: OutboxStatus | ""; eventType: string },
): Promise<OutboxListResponse> {
  const params = new URLSearchParams({ limit: "100" });
  if (filters.status) params.set("status", filters.status);
  if (filters.eventType.trim())
    params.set("eventType", filters.eventType.trim());
  return request(token, `/operations/outbox?${params}`);
}

export function retryOutboxEvent(
  token: string,
  eventId: string,
): Promise<OutboxEvent> {
  return request(token, `/operations/outbox/${eventId}/retry`, {
    method: "POST",
  });
}
