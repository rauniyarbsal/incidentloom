import type { Service } from "@/types/service-catalog";

export type Severity = "sev1" | "sev2" | "sev3" | "sev4";
export type IncidentStatus =
  | "triggered"
  | "acknowledged"
  | "investigating"
  | "mitigated"
  | "resolved"
  | "closed";

export interface Incident {
  id: string;
  number: number;
  title: string;
  description: string | null;
  severity: Severity;
  status: IncidentStatus;
  impact: string | null;
  commanderUserId: string | null;
  startedAt: string;
  detectedAt: string;
  mitigatedAt: string | null;
  resolvedAt: string | null;
  closedAt: string | null;
  createdByUserId: string;
  version: number;
  createdAt: string;
  updatedAt: string;
  affectedServices: { service: Service; impact: string | null }[];
}
export interface IncidentList {
  items: Incident[];
  total: number;
  offset: number;
  limit: number;
}
export interface CreateIncidentInput {
  title: string;
  description?: string;
  severity: Severity;
  impact?: string;
  startedAt: string;
  detectedAt: string;
  affectedServices: { serviceId: string; impact?: string }[];
}
