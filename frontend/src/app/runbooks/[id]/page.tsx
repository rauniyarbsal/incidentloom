"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, BookOpen, Pencil, X } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { FormEvent, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Dialog } from "@/components/dialog";
import { StatusBadge } from "@/components/status-badge";
import { useAuth } from "@/components/auth-provider";
import { useCurrentUser } from "@/hooks/use-current-user";
import { getRunbook, updateRunbook } from "@/lib/knowledge-api";
import { listServices } from "@/lib/service-catalog-api";
import type { Runbook, RunbookInput, RunbookStatus } from "@/types/knowledge";

export default function RunbookDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { accessToken } = useAuth();
  const user = useCurrentUser();
  const [editing, setEditing] = useState(false);
  const runbook = useQuery({
    queryKey: ["runbook", id],
    queryFn: () => getRunbook(accessToken as string, id),
    enabled: Boolean(accessToken && id),
  });
  return (
    <AppShell>
      <Link
        href="/runbooks"
        className="inline-flex items-center gap-2 text-sm text-muted-foreground"
      >
        <ArrowLeft size={15} />
        Back to runbooks
      </Link>
      {runbook.isLoading && (
        <div
          aria-label="Loading runbook"
          className="mt-6 h-72 animate-pulse rounded-xl border bg-muted/40"
        />
      )}
      {runbook.isError && (
        <div role="alert" className="alert-danger mt-6 p-6">
          Unable to load runbook: {runbook.error.message}
        </div>
      )}
      {runbook.data && (
        <>
          <header className="mt-6 flex flex-col justify-between gap-5 border-b pb-7 md:flex-row md:items-start">
            <div>
              <div className="flex items-center gap-2">
                <StatusBadge value={runbook.data.status} />
                <span className="text-xs text-muted-foreground">
                  Version {runbook.data.version}
                </span>
              </div>
              <h1 className="page-title mt-4">{runbook.data.title}</h1>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                {runbook.data.summary}
              </p>
            </div>
            {user.data?.role === "admin" && (
              <button
                onClick={() => setEditing(true)}
                className="btn-secondary"
              >
                <Pencil size={15} />
                Edit runbook
              </button>
            )}
          </header>
          <div className="mt-7 grid gap-5 lg:grid-cols-[1fr_260px]">
            <article className="rounded-xl border bg-card p-6">
              <div className="flex items-center gap-2 border-b pb-4">
                <BookOpen size={18} className="text-primary" />
                <h2 className="font-semibold">Response procedure</h2>
              </div>
              <div className="mt-5 whitespace-pre-wrap text-sm leading-7 text-foreground">
                {runbook.data.body}
              </div>
            </article>
            <aside className="h-fit rounded-xl border bg-card p-5">
              <h2 className="font-semibold">Metadata</h2>
              <dl className="mt-4 space-y-4 text-sm">
                <Detail
                  label="Service"
                  value={runbook.data.service?.name ?? "Organization-wide"}
                />
                <Detail label="Slug" value={runbook.data.slug} />
                <Detail
                  label="Author"
                  value={runbook.data.createdByDisplayName}
                />
                <Detail
                  label="Updated"
                  value={new Date(runbook.data.updatedAt).toLocaleString()}
                />
              </dl>
            </aside>
          </div>
          {editing && (
            <EditDialog
              token={accessToken as string}
              runbook={runbook.data}
              onClose={() => setEditing(false)}
            />
          )}
        </>
      )}
    </AppShell>
  );
}
function EditDialog({
  token,
  runbook,
  onClose,
}: {
  token: string;
  runbook: Runbook;
  onClose: () => void;
}) {
  const client = useQueryClient();
  const services = useQuery({
    queryKey: ["services", "runbook-edit"],
    queryFn: () => listServices(token, { query: "", tier: "", status: "" }),
  });
  const [form, setForm] = useState<RunbookInput>({
    serviceId: runbook.service?.id ?? null,
    title: runbook.title,
    slug: runbook.slug,
    summary: runbook.summary,
    body: runbook.body,
    status: runbook.status,
  });
  const mutation = useMutation({
    mutationFn: () => updateRunbook(token, runbook, form),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["runbook", runbook.id] }),
        client.invalidateQueries({ queryKey: ["runbooks"] }),
      ]);
      onClose();
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    mutation.mutate();
  }
  return (
    <Dialog onClose={onClose} labelledBy="edit-runbook-title">
      <form
        onSubmit={submit}
        className="modal-panel max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-xl p-5 sm:p-6"
      >
        <div className="flex justify-between">
          <h2 id="edit-runbook-title" className="text-xl font-semibold">
            Edit runbook
          </h2>
          <button
            type="button"
            aria-label="Close edit runbook form"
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
              onChange={(e) => setForm({ ...form, title: e.target.value })}
            />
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
          <Field label="Service">
            <select
              value={form.serviceId ?? ""}
              onChange={(e) =>
                setForm({ ...form, serviceId: e.target.value || null })
              }
            >
              <option value="">Organization-wide</option>
              {services.data?.items.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Slug">
            <input
              required
              value={form.slug}
              onChange={(e) => setForm({ ...form, slug: e.target.value })}
            />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Summary">
              <textarea
                rows={2}
                required
                value={form.summary}
                onChange={(e) => setForm({ ...form, summary: e.target.value })}
              />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Body">
              <textarea
                rows={10}
                required
                value={form.body}
                onChange={(e) => setForm({ ...form, body: e.target.value })}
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
          <button className="btn-primary">Save changes</button>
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
function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 break-words">{value}</dd>
    </div>
  );
}
