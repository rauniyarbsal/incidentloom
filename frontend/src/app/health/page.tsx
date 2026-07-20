"use client";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  RefreshCw,
  Server,
} from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { StatusBadge } from "@/components/status-badge";
import { getReadiness } from "@/lib/api";
import type { HealthResponse } from "@/types/health";

export default function HealthPage() {
  const query = useQuery({
    queryKey: ["system-readiness"],
    queryFn: ({ signal }) => getReadiness(signal),
    refetchInterval: 30_000,
  });
  return (
    <AppShell>
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="page-eyebrow">Platform operations</p>
          <h1 className="page-title mt-2">System health</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Live readiness checks from the IncidentLoom API.
          </p>
        </div>
        <button
          onClick={() => void query.refetch()}
          disabled={query.isFetching}
          className="flex items-center justify-center gap-2 rounded-lg border bg-card px-3 py-2 text-sm font-medium disabled:opacity-60"
        >
          <RefreshCw
            size={15}
            className={query.isFetching ? "animate-spin" : ""}
          />
          Refresh
        </button>
      </div>
      <div className="mt-7">
        {query.isLoading && <HealthLoading />}
        {query.isError && <HealthError message={query.error.message} />}
        {query.data && <HealthResult data={query.data} />}
      </div>
    </AppShell>
  );
}

function HealthLoading() {
  return (
    <div aria-label="Loading system health" className="space-y-3">
      {[1, 2, 3].map((n) => (
        <div
          key={n}
          className="h-24 animate-pulse rounded-xl border bg-muted/50"
        />
      ))}
    </div>
  );
}
function HealthError({ message }: { message: string }) {
  return (
    <div role="alert" className="alert-danger p-6">
      <AlertTriangle className="text-danger" />
      <h2 className="mt-4 font-semibold">Health data is unavailable</h2>
      <p className="mt-2 text-sm text-muted-foreground">
        {message}. Confirm the API container is ready, then retry.
      </p>
    </div>
  );
}
function HealthResult({ data }: { data: HealthResponse }) {
  const dependencies = data.dependencies ?? [];
  return (
    <div>
      <div className="mb-5 flex items-center gap-3 rounded-xl border bg-card p-4">
        <span
          className={`grid h-10 w-10 place-items-center rounded-full ${data.status === "ok" ? "bg-success-surface text-success" : "bg-warning-surface text-warning"}`}
        >
          {data.status === "ok" ? (
            <CheckCircle2 size={20} />
          ) : (
            <AlertTriangle size={20} />
          )}
        </span>
        <div>
          <p className="font-semibold">
            API is {data.status === "ok" ? "ready" : "degraded"}
          </p>
          <p className="text-sm text-muted-foreground">
            {data.service} · version {data.version}
          </p>
        </div>
      </div>
      {dependencies.length === 0 ? (
        <div className="rounded-xl border border-dashed p-8 text-center">
          <Server className="mx-auto text-muted-foreground" />
          <p className="mt-3 font-medium">No dependency details available</p>
          <p className="mt-1 text-sm text-muted-foreground">
            The API responded without dependency records.
          </p>
        </div>
      ) : (
        <div className="grid gap-3">
          {dependencies.map((item) => (
            <div
              key={item.name}
              className="flex items-center justify-between rounded-xl border bg-card p-5"
            >
              <div className="flex items-center gap-3">
                <span className="grid h-9 w-9 place-items-center rounded-lg bg-muted">
                  <Database size={17} />
                </span>
                <div>
                  <p className="font-medium capitalize">{item.name}</p>
                  <p className="text-xs text-muted-foreground">
                    Response in {item.latencyMs.toFixed(2)} ms
                  </p>
                </div>
              </div>
              <StatusBadge
                value={item.status}
                tone={item.status === "up" ? "success" : "danger"}
              />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
