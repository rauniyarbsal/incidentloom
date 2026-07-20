"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { DatabaseZap, RefreshCw, RotateCcw } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { StatusBadge } from "@/components/status-badge";
import { useAuth } from "@/components/auth-provider";
import { useCurrentUser } from "@/hooks/use-current-user";
import { getSemanticIndex, retrySemanticIndex } from "@/lib/semantic-index-api";
import type {
  SemanticEntityType,
  SemanticIndexStatus,
} from "@/types/semantic-index";

const entityTypes: SemanticEntityType[] = [
  "runbook",
  "evidence",
  "timeline",
  "incident",
  "service",
];
const statuses: SemanticIndexStatus[] = [
  "pending",
  "indexing",
  "indexed",
  "failed",
];

export default function SemanticIndexPage() {
  const { accessToken } = useAuth();
  const currentUser = useCurrentUser();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<SemanticIndexStatus | "">("");
  const [entityType, setEntityType] = useState<SemanticEntityType | "">("");
  const index = useQuery({
    queryKey: ["operations", "semantic-index", status, entityType],
    queryFn: () =>
      getSemanticIndex(accessToken as string, { status, entityType }),
    enabled: Boolean(accessToken && currentUser.data?.role === "admin"),
    refetchInterval: 5000,
  });
  const retry = useMutation({
    mutationFn: (value: { entityType: SemanticEntityType; entityId: string }) =>
      retrySemanticIndex(
        accessToken as string,
        value.entityType,
        value.entityId,
      ),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: ["operations", "semantic-index"],
      }),
  });

  useEffect(() => {
    if (currentUser.data && currentUser.data.role !== "admin")
      router.replace("/");
  }, [currentUser.data, router]);

  return (
    <AppShell>
      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
        <div>
          <p className="page-eyebrow">Platform operations</p>
          <h1 className="page-title mt-2">Semantic Index</h1>
          <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
            Rebuildable embedding projections for operational knowledge.
            PostgreSQL remains the source of truth.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {index.data && (
            <StatusBadge
              value={index.data.rebuildStatus}
              label={`Rebuild ${index.data.rebuildStatus}`}
            />
          )}
          <button
            onClick={() => void index.refetch()}
            className="btn-secondary"
          >
            <RefreshCw size={15} /> Refresh
          </button>
        </div>
      </div>

      {index.data && (
        <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
          {index.data.summaries.map((summary) => (
            <div
              key={summary.entityType}
              className="rounded-xl border bg-card p-4"
            >
              <div className="flex items-center justify-between">
                <p className="text-sm font-semibold capitalize">
                  {summary.entityType}
                </p>
                <DatabaseZap size={16} className="text-muted-foreground" />
              </div>
              <p className="mt-4 text-2xl font-semibold">{summary.indexed}</p>
              <p className="text-xs text-muted-foreground">
                of {summary.total} indexed
              </p>
              <div className="mt-3 flex gap-3 text-xs">
                <span>{summary.pending} pending</span>
                <span
                  className={
                    summary.failed ? "text-danger" : "text-muted-foreground"
                  }
                >
                  {summary.failed} failed
                </span>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="mt-6 flex flex-wrap gap-3 rounded-xl border bg-card p-4">
        <select
          aria-label="Filter semantic entity type"
          value={entityType}
          onChange={(event) =>
            setEntityType(event.target.value as SemanticEntityType | "")
          }
          className="h-10 rounded-lg border bg-background px-3 text-sm"
        >
          <option value="">All entity types</option>
          {entityTypes.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter semantic index status"
          value={status}
          onChange={(event) =>
            setStatus(event.target.value as SemanticIndexStatus | "")
          }
          className="h-10 rounded-lg border bg-background px-3 text-sm"
        >
          <option value="">All statuses</option>
          {statuses.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </div>

      {index.isLoading && (
        <div aria-label="Loading semantic index" className="mt-6 space-y-3">
          {[1, 2, 3].map((item) => (
            <div
              key={item}
              className="h-24 animate-pulse rounded-xl border bg-muted/40"
            />
          ))}
        </div>
      )}
      {index.isError && (
        <div role="alert" className="alert-danger mt-6 p-6">
          <p className="font-medium">Unable to load semantic indexing state</p>
          <p className="mt-1 text-sm text-muted-foreground">
            {index.error.message}
          </p>
        </div>
      )}
      {index.data?.items.length === 0 && (
        <div className="mt-6 rounded-xl border border-dashed p-12 text-center">
          <DatabaseZap className="mx-auto text-muted-foreground" />
          <h2 className="mt-4 font-semibold">No semantic index records</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Run a Docker reindex command or create operational knowledge.
          </p>
        </div>
      )}
      {index.data && index.data.items.length > 0 && (
        <div className="mt-6 overflow-hidden rounded-xl border bg-card">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b bg-muted/40 text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-3">Entity</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Embedding</th>
                  <th className="px-4 py-3">Last indexed</th>
                  <th className="px-4 py-3">Failure</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y">
                {index.data.items.map((record) => (
                  <tr key={record.id} className="align-top">
                    <td className="px-4 py-4">
                      <p className="font-medium capitalize">
                        {record.entityType}
                      </p>
                      <p className="mt-1 max-w-44 truncate font-mono text-xs text-muted-foreground">
                        {record.entityId}
                      </p>
                    </td>
                    <td className="px-4 py-4">
                      <StatusBadge value={record.status} />
                    </td>
                    <td className="px-4 py-4 text-xs">
                      <p>{record.embeddingVersion}</p>
                      <p className="mt-1 text-muted-foreground">
                        {record.indexedPoints} point
                        {record.indexedPoints === 1 ? "" : "s"}
                      </p>
                    </td>
                    <td className="px-4 py-4 text-xs text-muted-foreground">
                      {record.lastIndexedAt
                        ? new Date(record.lastIndexedAt).toLocaleString()
                        : "Not indexed"}
                    </td>
                    <td className="max-w-sm px-4 py-4 text-xs text-danger">
                      {record.lastError ?? "—"}
                    </td>
                    <td className="px-4 py-4">
                      {record.status === "failed" && (
                        <button
                          disabled={retry.isPending}
                          onClick={() =>
                            retry.mutate({
                              entityType: record.entityType,
                              entityId: record.entityId,
                            })
                          }
                          className="btn-secondary px-3 py-2 text-xs"
                        >
                          <RotateCcw size={13} /> Retry
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </AppShell>
  );
}
