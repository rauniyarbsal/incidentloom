export interface DependencyHealth {
  name: string;
  status: "up" | "down";
  latencyMs: number;
  detail?: string | null;
}
export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  dependencies?: DependencyHealth[] | null;
}
