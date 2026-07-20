export type OutboxStatus =
  | "pending"
  | "processing"
  | "completed"
  | "failed"
  | "dead_letter";

export interface OutboxEvent {
  id: string;
  organizationId: string;
  aggregateType: string;
  aggregateId: string;
  eventType: string;
  payload: Record<string, unknown>;
  status: OutboxStatus;
  availableAt: string;
  claimedAt: string | null;
  completedAt: string | null;
  attempts: number;
  maxAttempts: number;
  lastError: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface OutboxListResponse {
  items: OutboxEvent[];
  total: number;
  offset: number;
  limit: number;
}
