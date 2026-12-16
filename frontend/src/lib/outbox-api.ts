import type {
  OutboxEvent,
  OutboxListResponse,
  OutboxStatus,
} from "@/types/outbox";
import { authenticatedRequest } from "@/lib/auth-api";

function request<T>(
  token: string,
  path: string,
  init?: RequestInit,
): Promise<T> {
  return authenticatedRequest<T>(path, token, {
    ...init,
    errorPrefix: "Operations request failed",
  });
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
