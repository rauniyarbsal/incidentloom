import type { IncidentStatus, Severity } from "@/types/incidents";
import type { Service } from "@/types/service-catalog";

export type RunbookStatus = "draft" | "published" | "archived";
export type RelationshipType =
  | "similar"
  | "duplicate"
  | "regression"
  | "caused_by"
  | "follow_up";
export interface Runbook {
  id: string;
  service: Service | null;
  title: string;
  slug: string;
  summary: string;
  body: string;
  version: number;
  status: RunbookStatus;
  createdByUserId: string;
  createdByDisplayName: string;
  createdAt: string;
  updatedAt: string;
}
export interface RunbookList {
  items: Runbook[];
  total: number;
  offset: number;
  limit: number;
}
export interface RunbookInput {
  serviceId?: string | null;
  title: string;
  slug: string;
  summary: string;
  body: string;
  status: RunbookStatus;
}
export interface IncidentReference {
  id: string;
  number: number;
  title: string;
  severity: Severity;
  status: IncidentStatus;
  impact: string | null;
}
export interface RelatedIncident {
  id: string;
  relatedIncident: IncidentReference;
  relationshipType: RelationshipType;
  note: string | null;
  createdByDisplayName: string;
  createdAt: string;
}
