"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ChevronRight, Plus, Search, X } from "lucide-react";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Dialog } from "@/components/dialog";
import { StatusBadge } from "@/components/status-badge";
import { useAuth } from "@/components/auth-provider";
import { useCurrentUser } from "@/hooks/use-current-user";
import { createIncident, listIncidents } from "@/lib/incidents-api";
import { listServices } from "@/lib/service-catalog-api";
import type {
  CreateIncidentInput,
  IncidentStatus,
  Severity,
} from "@/types/incidents";

export default function IncidentsPage() {
  const { accessToken } = useAuth();
  const user = useCurrentUser();
  const [query, setQuery] = useState("");
  const [severity, setSeverity] = useState<Severity | "">("");
  const [status, setStatus] = useState<IncidentStatus | "">("");
  const [creating, setCreating] = useState(false);
  const incidents = useQuery({
    queryKey: ["incidents", query, severity, status],
    queryFn: () =>
      listIncidents(accessToken as string, { query, severity, status }),
    enabled: Boolean(accessToken),
  });
  const canManage =
    user.data?.role === "admin" || user.data?.role === "responder";
  return (
    <AppShell>
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="page-eyebrow">Incident response</p>
          <h1 className="page-title mt-2">Incidents</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Track active impact and recovery across your services.
          </p>
        </div>
        {canManage && (
          <button
            onClick={() => setCreating(true)}
            className="btn-primary h-10"
          >
            <Plus size={16} />
            Create incident
          </button>
        )}
      </div>
      <div className="mt-7 grid gap-3 rounded-xl border bg-card p-4 sm:grid-cols-[1fr_180px_180px]">
        <label className="flex items-center gap-2 rounded-lg border bg-background px-3">
          <Search size={16} />
          <input
            aria-label="Search incidents"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search title or impact"
            className="h-10 w-full bg-transparent text-sm outline-none"
          />
        </label>
        <select
          aria-label="Filter by severity"
          value={severity}
          onChange={(e) => setSeverity(e.target.value as Severity | "")}
          className="h-10 rounded-lg border bg-background px-3 text-sm"
        >
          <option value="">All severities</option>
          {[1, 2, 3, 4].map((n) => (
            <option key={n} value={`sev${n}`}>
              SEV{n}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter by status"
          value={status}
          onChange={(e) => setStatus(e.target.value as IncidentStatus | "")}
          className="h-10 rounded-lg border bg-background px-3 text-sm"
        >
          <option value="">All statuses</option>
          {[
            "triggered",
            "acknowledged",
            "investigating",
            "mitigated",
            "resolved",
            "closed",
          ].map((value) => (
            <option key={value}>{value}</option>
          ))}
        </select>
      </div>
      <div className="mt-5">
        {incidents.isLoading && (
          <div aria-label="Loading incidents" className="space-y-2">
            {[1, 2, 3].map((n) => (
              <div
                key={n}
                className="h-20 animate-pulse rounded-xl border bg-muted/40"
              />
            ))}
          </div>
        )}
        {incidents.isError && (
          <div role="alert" className="alert-danger p-6">
            Unable to load incidents: {incidents.error.message}
          </div>
        )}
        {incidents.data?.items.length === 0 && (
          <div className="rounded-xl border border-dashed p-12 text-center">
            <AlertTriangle className="mx-auto text-muted-foreground" />
            <h2 className="mt-4 font-semibold">No incidents found</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Your operational slate is clear.
            </p>
          </div>
        )}
        {incidents.data && incidents.data.items.length > 0 && (
          <div className="overflow-hidden rounded-xl border bg-card">
            {incidents.data.items.map((item) => (
              <Link
                key={item.id}
                href={`/incidents/${item.id}`}
                className="grid gap-3 border-b px-5 py-4 last:border-0 hover:bg-muted/40 md:grid-cols-[100px_1fr_150px_130px_24px] md:items-center"
              >
                <span className="font-mono text-sm text-muted-foreground">
                  INC-{item.number}
                </span>
                <div>
                  <p className="font-medium">{item.title}</p>
                  <p className="mt-1 line-clamp-1 text-xs text-muted-foreground">
                    {item.impact}
                  </p>
                </div>
                <StatusBadge value={item.severity} />
                <StatusBadge value={item.status} />
                <ChevronRight size={16} />
              </Link>
            ))}
          </div>
        )}
      </div>
      {creating && <CreateDialog onClose={() => setCreating(false)} />}
    </AppShell>
  );
}
function CreateDialog({ onClose }: { onClose: () => void }) {
  const { accessToken } = useAuth();
  const client = useQueryClient();
  const services = useQuery({
    queryKey: ["services", "incident-picker"],
    queryFn: () =>
      listServices(accessToken as string, { query: "", tier: "", status: "" }),
    enabled: Boolean(accessToken),
  });
  const now = new Date().toISOString().slice(0, 16);
  const [form, setForm] = useState<CreateIncidentInput>({
    title: "",
    description: "",
    severity: "sev2",
    impact: "",
    startedAt: now,
    detectedAt: now,
    affectedServices: [],
  });
  const mutation = useMutation({
    mutationFn: () =>
      createIncident(accessToken as string, {
        ...form,
        startedAt: new Date(form.startedAt).toISOString(),
        detectedAt: new Date(form.detectedAt).toISOString(),
      }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["incidents"] });
      onClose();
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    mutation.mutate();
  }
  return (
    <Dialog onClose={onClose} labelledBy="create-incident-title">
      <form
        onSubmit={submit}
        className="modal-panel max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-xl p-5 sm:p-6"
      >
        <div className="flex justify-between">
          <div>
            <h2 id="create-incident-title" className="text-xl font-semibold">
              Create incident
            </h2>
            <p className="text-sm text-muted-foreground">
              Start a coordinated response.
            </p>
          </div>
          <button
            type="button"
            aria-label="Close create incident form"
            onClick={onClose}
          >
            <X />
          </button>
        </div>
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          <label className="sm:col-span-2 text-sm">
            Title
            <input
              required
              minLength={2}
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              className="mt-1 h-10 w-full rounded-lg border bg-background px-3"
            />
          </label>
          <label className="text-sm">
            Severity
            <select
              value={form.severity}
              onChange={(e) =>
                setForm({ ...form, severity: e.target.value as Severity })
              }
              className="mt-1 h-10 w-full rounded-lg border bg-background px-3"
            >
              {[1, 2, 3, 4].map((n) => (
                <option key={n} value={`sev${n}`}>
                  SEV{n}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            Affected service
            <select
              aria-label="Affected service"
              value={form.affectedServices[0]?.serviceId ?? ""}
              onChange={(e) =>
                setForm({
                  ...form,
                  affectedServices: e.target.value
                    ? [{ serviceId: e.target.value, impact: form.impact }]
                    : [],
                })
              }
              className="mt-1 h-10 w-full rounded-lg border bg-background px-3"
            >
              <option value="">None</option>
              {services.data?.items.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            Started at
            <input
              type="datetime-local"
              value={form.startedAt}
              onChange={(e) => setForm({ ...form, startedAt: e.target.value })}
              className="mt-1 h-10 w-full rounded-lg border bg-background px-3"
            />
          </label>
          <label className="text-sm">
            Detected at
            <input
              type="datetime-local"
              value={form.detectedAt}
              onChange={(e) => setForm({ ...form, detectedAt: e.target.value })}
              className="mt-1 h-10 w-full rounded-lg border bg-background px-3"
            />
          </label>
          <label className="sm:col-span-2 text-sm">
            Impact
            <textarea
              rows={3}
              value={form.impact}
              onChange={(e) => setForm({ ...form, impact: e.target.value })}
              className="mt-1 w-full rounded-lg border bg-background p-3"
            />
          </label>
        </div>
        {mutation.isError && (
          <p role="alert" className="mt-3 text-sm text-danger">
            {mutation.error.message}
          </p>
        )}
        <div className="mt-6 flex justify-end gap-3">
          <button type="button" onClick={onClose} className="btn-secondary">
            Cancel
          </button>
          <button disabled={mutation.isPending} className="btn-primary">
            {mutation.isPending ? "Creating…" : "Create incident"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
