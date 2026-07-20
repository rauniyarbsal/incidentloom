"use client";

import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  DatabaseZap,
  Search,
  Server,
  ShieldAlert,
  Siren,
} from "lucide-react";
import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { StatusBadge } from "@/components/status-badge";
import { useAuth } from "@/components/auth-provider";
import { useCurrentUser } from "@/hooks/use-current-user";
import { listIncidents } from "@/lib/incidents-api";
import { getSemanticIndex } from "@/lib/semantic-index-api";

const activeStatuses = new Set([
  "triggered",
  "acknowledged",
  "investigating",
  "mitigated",
]);

export default function HomePage() {
  const { accessToken } = useAuth();
  const user = useCurrentUser();
  const incidents = useQuery({
    queryKey: ["incidents", "overview"],
    queryFn: () =>
      listIncidents(accessToken as string, {
        query: "",
        severity: "",
        status: "",
      }),
    enabled: Boolean(accessToken),
  });
  const semantic = useQuery({
    queryKey: ["operations", "semantic-index", "overview"],
    queryFn: () =>
      getSemanticIndex(accessToken as string, { status: "", entityType: "" }),
    enabled: Boolean(accessToken && user.data?.role === "admin"),
  });

  const items = incidents.data?.items ?? [];
  const active = items.filter((item) => activeStatuses.has(item.status));
  const severe = active.filter((item) =>
    ["sev1", "sev2"].includes(item.severity),
  );
  const recent = [...items]
    .sort((a, b) => Date.parse(b.updatedAt) - Date.parse(a.updatedAt))
    .slice(0, 5);
  const serviceCounts = new Map<
    string,
    { id: string; name: string; count: number }
  >();
  for (const incident of active) {
    for (const { service } of incident.affectedServices) {
      const current = serviceCounts.get(service.id);
      serviceCounts.set(service.id, {
        id: service.id,
        name: service.name,
        count: (current?.count ?? 0) + 1,
      });
    }
  }
  const activeServices = [...serviceCounts.values()].sort(
    (a, b) => b.count - a.count,
  );

  return (
    <AppShell>
      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
        <div>
          <p className="page-eyebrow">Investigation overview</p>
          <h1 className="display-heading mt-2">
            Operational memory, ready for investigation.
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted-foreground">
            Enter active incidents, review recent evidence, and retrieve
            grounded operational knowledge without leaving the human-controlled
            workflow.
          </p>
        </div>
        <div className="flex gap-2">
          <Link className="btn-secondary" href="/search">
            <Search className="mr-2 inline" size={15} /> Search knowledge
          </Link>
          <Link className="btn-primary" href="/incidents">
            Open incidents <ArrowRight className="ml-2 inline" size={15} />
          </Link>
        </div>
      </div>

      {incidents.isLoading && (
        <div
          aria-label="Loading overview"
          className="mt-7 grid gap-4 md:grid-cols-3"
        >
          {[1, 2, 3].map((item) => (
            <div
              key={item}
              className="h-32 animate-pulse rounded-xl bg-muted/50"
            />
          ))}
        </div>
      )}
      {incidents.isError && (
        <div role="alert" className="alert-danger mt-7 p-5">
          <p className="font-medium">
            Unable to load the investigation overview
          </p>
          <p className="mt-1 text-sm text-muted-foreground">
            {incidents.error.message}
          </p>
        </div>
      )}
      {incidents.data && (
        <>
          <div className="mt-7 grid gap-4 md:grid-cols-3">
            <Metric
              icon={Siren}
              label="Active incidents"
              value={active.length}
            />
            <Metric
              icon={ShieldAlert}
              label="Active SEV1 / SEV2"
              value={severe.length}
            />
            <Metric
              icon={Server}
              label="Services with active impact"
              value={activeServices.length}
            />
          </div>
          <div className="mt-5 grid min-w-0 gap-5 xl:grid-cols-[1.45fr_1fr]">
            <section className="min-w-0 rounded-xl border bg-card p-5">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="font-semibold">Recently updated incidents</h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Continue the most recent investigation work.
                  </p>
                </div>
                <Link
                  href="/incidents"
                  className="text-sm font-medium text-primary"
                >
                  View all
                </Link>
              </div>
              <div className="mt-4 divide-y">
                {recent.map((incident) => (
                  <Link
                    key={incident.id}
                    href={`/incidents/${incident.id}`}
                    className="flex min-w-0 flex-col items-start gap-3 py-3 outline-none focus-visible:ring-2 focus-visible:ring-primary sm:flex-row sm:items-center sm:justify-between sm:gap-4"
                  >
                    <div className="w-full min-w-0 sm:w-auto sm:flex-1">
                      <p className="truncate text-sm font-medium">
                        INC-{incident.number} · {incident.title}
                      </p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        Updated {new Date(incident.updatedAt).toLocaleString()}
                      </p>
                    </div>
                    <div className="flex shrink-0 flex-wrap gap-2 text-xs uppercase">
                      <StatusBadge value={incident.severity} />
                      <StatusBadge value={incident.status} />
                    </div>
                  </Link>
                ))}
                {recent.length === 0 && (
                  <p className="py-8 text-center text-sm text-muted-foreground">
                    No incidents yet. Create one to begin an investigation.
                  </p>
                )}
              </div>
            </section>
            <div className="space-y-5">
              <section className="rounded-xl border bg-card p-5">
                <h2 className="font-semibold">
                  Services with active incidents
                </h2>
                <div className="mt-4 space-y-2">
                  {activeServices.slice(0, 5).map((service) => (
                    <Link
                      key={service.id}
                      href={`/services/${service.id}`}
                      className="flex justify-between rounded-lg border p-3 text-sm outline-none hover:bg-muted/40 focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <span className="font-medium">{service.name}</span>
                      <span className="text-muted-foreground">
                        {service.count} active
                      </span>
                    </Link>
                  ))}
                  {activeServices.length === 0 && (
                    <p className="text-sm text-muted-foreground">
                      No services have active impact.
                    </p>
                  )}
                </div>
              </section>
              {user.data?.role === "admin" && (
                <section className="rounded-xl border bg-card p-5">
                  <div className="flex items-center gap-2">
                    <DatabaseZap size={17} className="text-primary" />
                    <h2 className="font-semibold">Semantic index</h2>
                  </div>
                  <p className="mt-3 text-sm text-muted-foreground">
                    {semantic.isLoading
                      ? "Checking projection health…"
                      : semantic.isError
                        ? "Index health is currently unavailable."
                        : `Rebuild status: ${semantic.data?.rebuildStatus ?? "unknown"}.`}
                  </p>
                  <Link
                    href="/operations/semantic-index"
                    className="mt-3 inline-block text-sm font-medium text-primary"
                  >
                    Open index operations
                  </Link>
                </section>
              )}
            </div>
          </div>
        </>
      )}
    </AppShell>
  );
}

function Metric({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof Siren;
  label: string;
  value: number;
}) {
  return (
    <section className="rounded-xl border bg-card p-5">
      <Icon size={18} className="text-primary" />
      <p className="mt-5 text-3xl font-semibold">{value}</p>
      <p className="mt-1 text-sm text-muted-foreground">{label}</p>
    </section>
  );
}
