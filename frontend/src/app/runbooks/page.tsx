"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, ChevronRight, Plus, Search, X } from "lucide-react";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Dialog } from "@/components/dialog";
import { StatusBadge } from "@/components/status-badge";
import { useAuth } from "@/components/auth-provider";
import { useCurrentUser } from "@/hooks/use-current-user";
import { createRunbook, listRunbooks } from "@/lib/knowledge-api";
import { listServices } from "@/lib/service-catalog-api";
import type { RunbookInput, RunbookStatus } from "@/types/knowledge";

export default function RunbooksPage() {
  const { accessToken } = useAuth();
  const user = useCurrentUser();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<RunbookStatus | "">("");
  const [serviceId, setServiceId] = useState("");
  const [creating, setCreating] = useState(false);
  const services = useQuery({
    queryKey: ["services", "runbook-filter"],
    queryFn: () =>
      listServices(accessToken as string, { query: "", tier: "", status: "" }),
    enabled: Boolean(accessToken),
  });
  const runbooks = useQuery({
    queryKey: ["runbooks", query, status, serviceId],
    queryFn: () =>
      listRunbooks(accessToken as string, { query, status, serviceId }),
    enabled: Boolean(accessToken),
  });
  const admin = user.data?.role === "admin";
  return (
    <AppShell>
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="page-eyebrow">Operational knowledge</p>
          <h1 className="page-title mt-2">Runbooks</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Versioned response procedures tied to services and known failure
            modes.
          </p>
        </div>
        {admin && (
          <button
            onClick={() => setCreating(true)}
            className="btn-primary h-10"
          >
            <Plus size={16} />
            Create runbook
          </button>
        )}
      </div>
      <div className="mt-7 grid gap-3 rounded-xl border bg-card p-4 md:grid-cols-[1fr_170px_220px]">
        <label className="flex items-center gap-2 rounded-lg border bg-background px-3">
          <Search size={16} />
          <input
            aria-label="Search runbooks"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search title or summary"
            className="h-10 w-full bg-transparent text-sm outline-none"
          />
        </label>
        <select
          aria-label="Filter by status"
          value={status}
          onChange={(e) => setStatus(e.target.value as RunbookStatus | "")}
          className="h-10 rounded-lg border bg-background px-3 text-sm"
        >
          <option value="">All statuses</option>
          <option value="published">Published</option>
          {admin && (
            <>
              <option value="draft">Draft</option>
              <option value="archived">Archived</option>
            </>
          )}
        </select>
        <select
          aria-label="Filter by service"
          value={serviceId}
          onChange={(e) => setServiceId(e.target.value)}
          className="h-10 rounded-lg border bg-background px-3 text-sm"
        >
          <option value="">All services</option>
          {services.data?.items.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
      </div>
      <div className="mt-5">
        {runbooks.isLoading && <Loading />}
        {runbooks.isError && <ErrorBox message={runbooks.error.message} />}{" "}
        {runbooks.data?.items.length === 0 && (
          <div className="rounded-xl border border-dashed p-12 text-center">
            <BookOpen className="mx-auto text-muted-foreground" />
            <h2 className="mt-4 font-semibold">No runbooks found</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Adjust the filters or document a response procedure.
            </p>
          </div>
        )}
        {runbooks.data && runbooks.data.items.length > 0 && (
          <div className="overflow-hidden rounded-xl border bg-card">
            {runbooks.data.items.map((item) => (
              <Link
                key={item.id}
                href={`/runbooks/${item.id}`}
                className="grid gap-3 border-b px-5 py-4 last:border-0 hover:bg-muted/40 md:grid-cols-[1fr_180px_120px_24px] md:items-center"
              >
                <div>
                  <p className="font-medium">{item.title}</p>
                  <p className="mt-1 line-clamp-1 text-xs text-muted-foreground">
                    {item.summary}
                  </p>
                </div>
                <p className="text-sm text-muted-foreground">
                  {item.service?.name ?? "Organization-wide"}
                </p>
                <StatusBadge value={item.status} />
                <ChevronRight size={16} />
              </Link>
            ))}
          </div>
        )}
      </div>
      {creating && (
        <RunbookDialog
          token={accessToken as string}
          services={services.data?.items ?? []}
          onClose={() => setCreating(false)}
        />
      )}
    </AppShell>
  );
}
function RunbookDialog({
  token,
  services,
  onClose,
}: {
  token: string;
  services: Awaited<ReturnType<typeof listServices>>["items"];
  onClose: () => void;
}) {
  const client = useQueryClient();
  const [form, setForm] = useState<RunbookInput>({
    title: "",
    slug: "",
    summary: "",
    body: "",
    status: "draft",
    serviceId: null,
  });
  const mutation = useMutation({
    mutationFn: () => createRunbook(token, form),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["runbooks"] });
      onClose();
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    mutation.mutate();
  }
  return (
    <Dialog onClose={onClose} labelledBy="create-runbook-title">
      <form
        onSubmit={submit}
        className="modal-panel max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-xl p-5 sm:p-6"
      >
        <div className="flex justify-between">
          <div>
            <h2 id="create-runbook-title" className="text-xl font-semibold">
              Create runbook
            </h2>
            <p className="text-sm text-muted-foreground">
              Document a repeatable operational response.
            </p>
          </div>
          <button
            type="button"
            aria-label="Close create runbook form"
            onClick={onClose}
          >
            <X />
          </button>
        </div>
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          <Field label="Title">
            <input
              required
              value={form.title}
              onChange={(e) => {
                const title = e.target.value;
                setForm({
                  ...form,
                  title,
                  slug: title
                    .toLowerCase()
                    .replace(/[^a-z0-9]+/g, "-")
                    .replace(/^-|-$/g, ""),
                });
              }}
            />
          </Field>
          <Field label="Slug">
            <input
              required
              value={form.slug}
              onChange={(e) => setForm({ ...form, slug: e.target.value })}
            />
          </Field>
          <Field label="Service">
            <select
              value={form.serviceId ?? ""}
              onChange={(e) =>
                setForm({ ...form, serviceId: e.target.value || null })
              }
            >
              <option value="">Organization-wide</option>
              {services.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Status">
            <select
              value={form.status}
              onChange={(e) =>
                setForm({ ...form, status: e.target.value as RunbookStatus })
              }
            >
              <option value="draft">Draft</option>
              <option value="published">Published</option>
              <option value="archived">Archived</option>
            </select>
          </Field>
          <div className="sm:col-span-2">
            <Field label="Summary">
              <textarea
                required
                rows={2}
                value={form.summary}
                onChange={(e) => setForm({ ...form, summary: e.target.value })}
              />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Body">
              <textarea
                required
                rows={10}
                value={form.body}
                onChange={(e) => setForm({ ...form, body: e.target.value })}
                placeholder="Response steps, checks, and escalation guidance…"
              />
            </Field>
          </div>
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
          <button className="btn-primary">Create runbook</button>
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
    <label className="block text-sm font-medium [&_input]:mt-1 [&_input]:h-10 [&_input]:w-full [&_input]:rounded-lg [&_input]:border [&_input]:bg-background [&_input]:px-3 [&_select]:mt-1 [&_select]:h-10 [&_select]:w-full [&_select]:rounded-lg [&_select]:border [&_select]:bg-background [&_select]:px-3 [&_textarea]:mt-1 [&_textarea]:w-full [&_textarea]:rounded-lg [&_textarea]:border [&_textarea]:bg-background [&_textarea]:p-3">
      {label}
      {children}
    </label>
  );
}
function Loading() {
  return (
    <div aria-label="Loading runbooks" className="space-y-2">
      {[1, 2, 3, 4].map((n) => (
        <div
          key={n}
          className="h-20 animate-pulse rounded-xl border bg-muted/40"
        />
      ))}
    </div>
  );
}
function ErrorBox({ message }: { message: string }) {
  return (
    <div role="alert" className="alert-danger p-6">
      Unable to load runbooks: {message}
    </div>
  );
}
