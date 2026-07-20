import type { Service } from "@/types/service-catalog";

export type TimelineEventKind =
  | "note"
  | "decision"
  | "status_change"
  | "evidence_added"
  | "commander_update"
  | "service_update";
export type EvidenceSourceType =
  | "log"
  | "metric"
  | "trace"
  | "alert"
  | "deploy"
  | "runbook"
  | "manual_note"
  | "external_link";
export interface TimelineEvent {
  id: string;
  kind: TimelineEventKind;
  message: string;
  occurredAt: string;
  actorUserId: string | null;
  actorDisplayName: string | null;
  metadata: Record<string, unknown>;
  createdAt: string;
}
export interface EvidenceItem {
  id: string;
  service: Service | null;
  sourceType: EvidenceSourceType;
  title: string;
  content: string;
  externalUrl: string | null;
  occurredAt: string | null;
  metadata: Record<string, unknown>;
  createdByUserId: string;
  createdByDisplayName: string;
  createdAt: string;
  updatedAt: string;
}
export interface CreateEvidenceInput {
  serviceId?: string;
  sourceType: EvidenceSourceType;
  title: string;
  content: string;
  externalUrl?: string;
  occurredAt?: string;
  metadata?: Record<string, unknown>;
}
