"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Boxes, ChevronRight, Plus, Search, X } from "lucide-react";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Dialog } from "@/components/dialog";
import { StatusBadge } from "@/components/status-badge";
import { useAuth } from "@/components/auth-provider";
import { useCurrentUser } from "@/hooks/use-current-user";
import {
  createService,
  listServices,
  listTeams,
} from "@/lib/service-catalog-api";
import type {
  CreateServiceInput,
  LifecycleStatus,
  ServiceTier,
} from "@/types/service-catalog";

export default function ServicesPage() {
  const { accessToken } = useAuth();
  const currentUser = useCurrentUser();
  const [query, setQuery] = useState("");
  const [tier, setTier] = useState<ServiceTier | "">("");
  const [status, setStatus] = useState<LifecycleStatus | "">("");
  const [creating, setCreating] = useState(false);
  const services = useQuery({
    queryKey: ["services", query, tier, status],
    queryFn: () => listServices(accessToken as string, { query, tier, status }),
    enabled: Boolean(accessToken),
  });

  return (
    <AppShell>
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="page-eyebrow">Service catalog</p>
          <h1 className="page-title mt-2">Services</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Ownership, operational tier, and lifecycle metadata for your
            organization.
          </p>
        </div>
        {currentUser.data?.role === "admin" && (
          <button
            onClick={() => setCreating(true)}
            className="btn-primary h-10"
          >
            <Plus size={16} />
            Add service
          </button>
        )}
      </div>
      <div className="mt-7 grid gap-3 rounded-xl border bg-card p-4 sm:grid-cols-[1fr_180px_180px]">
        <label className="flex items-center gap-2 rounded-lg border bg-background px-3">
          <Search size={16} className="text-muted-foreground" />
          <input
            aria-label="Search services"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            className="h-10 w-full bg-transparent text-sm outline-none"
            placeholder="Search name, slug, or description"
          />
        </label>
        <select
          aria-label="Filter by tier"
          value={tier}
          onChange={(event) => setTier(event.target.value as ServiceTier | "")}
          className="h-10 rounded-lg border bg-background px-3 text-sm"
        >
          <option value="">All tiers</option>
          <option value="tier_1">Tier 1</option>
          <option value="tier_2">Tier 2</option>
          <option value="tier_3">Tier 3</option>
          <option value="internal">Internal</option>
        </select>
        <select
          aria-label="Filter by status"
          value={status}
          onChange={(event) =>
            setStatus(event.target.value as LifecycleStatus | "")
          }
          className="h-10 rounded-lg border bg-background px-3 text-sm"
        >
          <option value="">All statuses</option>
          <option value="production">Production</option>
          <option value="staging">Staging</option>
          <option value="deprecated">Deprecated</option>
          <option value="retired">Retired</option>
        </select>
      </div>
      <div className="mt-5">
        {services.isLoading && <ServiceLoading />}
        {services.isError && (
          <div role="alert" className="alert-danger p-6">
            <p className="font-medium">Unable to load services</p>
            <p className="mt-1 text-sm text-muted-foreground">
              {services.error.message}
            </p>
          </div>
        )}
        {services.data?.items.length === 0 && (
          <div className="rounded-xl border border-dashed p-12 text-center">
            <Boxes className="mx-auto text-muted-foreground" />
            <h2 className="mt-4 font-semibold">No services found</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Adjust the filters or add the first service.
            </p>
          </div>
        )}
        {services.data && services.data.items.length > 0 && (
          <div className="overflow-hidden rounded-xl border bg-card">
            <div className="hidden grid-cols-[1.5fr_1fr_130px_130px_32px] gap-4 border-b bg-muted/40 px-5 py-3 text-xs font-medium uppercase tracking-wide text-muted-foreground md:grid">
              <span>Service</span>
              <span>Owner</span>
              <span>Tier</span>
              <span>Status</span>
              <span />
            </div>
            {services.data.items.map((service) => (
              <Link
                href={`/services/${service.id}`}
                key={service.id}
                className="grid gap-3 border-b px-5 py-4 transition last:border-0 hover:bg-muted/40 md:grid-cols-[1.5fr_1fr_130px_130px_32px] md:items-center"
              >
                <div>
                  <p className="font-medium">{service.name}</p>
                  <p className="mt-1 line-clamp-1 text-xs text-muted-foreground">
                    {service.description ?? service.slug}
                  </p>
                </div>
                <p className="text-sm text-muted-foreground">
                  {service.owningTeam.name}
                </p>
                <StatusBadge value={service.tier} />
                <StatusBadge value={service.lifecycleStatus} />
                <ChevronRight
                  size={16}
                  className="hidden text-muted-foreground md:block"
                />
              </Link>
            ))}
          </div>
        )}
      </div>
      {creating && <CreateServiceDialog onClose={() => setCreating(false)} />}
    </AppShell>
  );
}

function ServiceLoading() {
  return (
    <div aria-label="Loading services" className="space-y-2">
      {[1, 2, 3, 4].map((item) => (
        <div
          key={item}
          className="h-20 animate-pulse rounded-xl border bg-muted/40"
        />
      ))}
    </div>
  );
}

function CreateServiceDialog({ onClose }: { onClose: () => void }) {
  const { accessToken } = useAuth();
  const queryClient = useQueryClient();
  const teams = useQuery({
    queryKey: ["teams"],
    queryFn: () => listTeams(accessToken as string),
    enabled: Boolean(accessToken),
  });
  const [form, setForm] = useState<CreateServiceInput>({
    owningTeamId: "",
    name: "",
    slug: "",
    description: "",
    tier: "tier_2",
    lifecycleStatus: "production",
    repositoryUrl: "",
    runbookUrl: "",
  });
  const mutation = useMutation({
    mutationFn: () => createService(accessToken as string, form),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["services"] });
      onClose();
    },
  });
  function set<K extends keyof CreateServiceInput>(
    key: K,
    value: CreateServiceInput[K],
  ) {
    setForm((current) => ({ ...current, [key]: value }));
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    mutation.mutate();
  }
  return (
    <Dialog onClose={onClose} labelledBy="create-service-title">
      <form
        onSubmit={submit}
        className="modal-panel max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-xl p-5 sm:p-6"
      >
        <div className="flex items-start justify-between">
          <div>
            <h2 id="create-service-title" className="text-xl font-semibold">
              Add service
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Register ownership and operational metadata.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close create service form"
            className="grid h-8 w-8 place-items-center rounded-lg border"
          >
            <X size={15} />
          </button>
        </div>
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          <Field label="Name">
            <input
              required
              value={form.name}
              onChange={(event) => {
                set("name", event.target.value);
                set(
                  "slug",
                  event.target.value
                    .toLowerCase()
                    .replace(/[^a-z0-9]+/g, "-")
                    .replace(/^-|-$/g, ""),
                );
              }}
            />
          </Field>
          <Field label="Slug">
            <input
              required
              pattern="[a-z0-9]+(?:-[a-z0-9]+)*"
              value={form.slug}
              onChange={(event) => set("slug", event.target.value)}
            />
          </Field>
          <Field label="Owning team">
            <select
              required
              value={form.owningTeamId}
              onChange={(event) => set("owningTeamId", event.target.value)}
            >
              <option value="">Select team</option>
              {teams.data?.map((team) => (
                <option key={team.id} value={team.id}>
                  {team.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Tier">
            <select
              value={form.tier}
              onChange={(event) =>
                set("tier", event.target.value as ServiceTier)
              }
            >
              <option value="tier_1">Tier 1</option>
              <option value="tier_2">Tier 2</option>
              <option value="tier_3">Tier 3</option>
              <option value="internal">Internal</option>
            </select>
          </Field>
          <Field label="Lifecycle status">
            <select
              value={form.lifecycleStatus}
              onChange={(event) =>
                set("lifecycleStatus", event.target.value as LifecycleStatus)
              }
            >
              <option value="production">Production</option>
              <option value="staging">Staging</option>
              <option value="deprecated">Deprecated</option>
              <option value="retired">Retired</option>
            </select>
          </Field>
          <Field label="Repository URL">
            <input
              type="url"
              value={form.repositoryUrl}
              onChange={(event) => set("repositoryUrl", event.target.value)}
              placeholder="https://github.com/…"
            />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Description">
              <textarea
                rows={3}
                value={form.description}
                onChange={(event) => set("description", event.target.value)}
              />
            </Field>
          </div>
          <Field label="Runbook URL">
            <input
              type="url"
              value={form.runbookUrl}
              onChange={(event) => set("runbookUrl", event.target.value)}
              placeholder="https://runbooks…"
            />
          </Field>
        </div>
        {mutation.isError && (
          <p role="alert" className="mt-4 text-sm text-danger">
            {mutation.error.message}
          </p>
        )}
        <div className="mt-6 flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            className="btn-secondary h-10"
          >
            Cancel
          </button>
          <button
            disabled={mutation.isPending || teams.isLoading}
            className="btn-primary h-10"
          >
            {mutation.isPending ? "Creating…" : "Create service"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block text-sm font-medium [&_input]:mt-2 [&_input]:h-10 [&_input]:w-full [&_input]:rounded-lg [&_input]:border [&_input]:bg-background [&_input]:px-3 [&_select]:mt-2 [&_select]:h-10 [&_select]:w-full [&_select]:rounded-lg [&_select]:border [&_select]:bg-background [&_select]:px-3 [&_textarea]:mt-2 [&_textarea]:w-full [&_textarea]:rounded-lg [&_textarea]:border [&_textarea]:bg-background [&_textarea]:p-3">
      {label}
      {children}
    </label>
  );
}
