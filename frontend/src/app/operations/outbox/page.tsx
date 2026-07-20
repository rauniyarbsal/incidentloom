"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, RotateCcw } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { StatusBadge } from "@/components/status-badge";
import { useAuth } from "@/components/auth-provider";
import { useCurrentUser } from "@/hooks/use-current-user";
import { listOutboxEvents, retryOutboxEvent } from "@/lib/outbox-api";
import type { OutboxStatus } from "@/types/outbox";

const statuses: OutboxStatus[] = [
  "pending",
  "processing",
  "completed",
  "failed",
  "dead_letter",
];

export default function OutboxPage() {
  const { accessToken } = useAuth();
  const currentUser = useCurrentUser();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<OutboxStatus | "">("");
  const [eventType, setEventType] = useState("");
  const events = useQuery({
    queryKey: ["operations", "outbox", status, eventType],
    queryFn: () =>
      listOutboxEvents(accessToken as string, { status, eventType }),
    enabled: Boolean(accessToken && currentUser.data?.role === "admin"),
    refetchInterval: 5000,
  });
  const retry = useMutation({
    mutationFn: (eventId: string) =>
      retryOutboxEvent(accessToken as string, eventId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["operations", "outbox"] }),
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
          <h1 className="page-title mt-2">Outbox events</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Delivery state for IncidentLoom&apos;s internal asynchronous work
            pipeline.
          </p>
        </div>
        <button onClick={() => void events.refetch()} className="btn-secondary">
          <RefreshCw size={15} /> Refresh
        </button>
      </div>

      <div className="mt-6 flex flex-wrap gap-3 rounded-xl border bg-card p-4">
        <select
          aria-label="Filter outbox status"
          value={status}
          onChange={(event) =>
            setStatus(event.target.value as OutboxStatus | "")
          }
          className="h-10 rounded-lg border bg-background px-3 text-sm"
        >
          <option value="">All statuses</option>
          {statuses.map((item) => (
            <option key={item} value={item}>
              {item.replace("_", " ")}
            </option>
          ))}
        </select>
        <input
          aria-label="Filter outbox event type"
          value={eventType}
          onChange={(event) => setEventType(event.target.value)}
          placeholder="Event type, e.g. incident.created"
          className="h-10 min-w-72 rounded-lg border bg-background px-3 text-sm"
        />
      </div>

      {currentUser.data && currentUser.data.role !== "admin" && (
        <div role="alert" className="mt-6 rounded-xl border p-6">
          Administrator access is required.
        </div>
      )}
      {events.isLoading && (
        <div aria-label="Loading outbox events" className="mt-6 space-y-3">
          {[1, 2, 3].map((item) => (
            <div
              key={item}
              className="h-24 animate-pulse rounded-xl border bg-muted/40"
            />
          ))}
        </div>
      )}
      {events.isError && (
        <div role="alert" className="alert-danger mt-6 p-6">
          <p className="font-medium">Unable to load outbox events</p>
          <p className="mt-1 text-sm text-muted-foreground">
            {events.error.message}
          </p>
        </div>
      )}
      {events.data?.items.length === 0 && (
        <div className="mt-6 rounded-xl border border-dashed p-12 text-center">
          <h2 className="font-semibold">No outbox events</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            No events match the current pipeline filters.
          </p>
        </div>
      )}
      {events.data && events.data.items.length > 0 && (
        <div className="mt-6 overflow-hidden rounded-xl border bg-card">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b bg-muted/40 text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-3">Event</th>
                  <th className="px-4 py-3">Aggregate</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Attempts</th>
                  <th className="px-4 py-3">Timestamps / error</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y">
                {events.data.items.map((event) => (
                  <tr key={event.id} className="align-top">
                    <td className="px-4 py-4 font-medium">{event.eventType}</td>
                    <td className="px-4 py-4 text-muted-foreground">
                      <p>{event.aggregateType}</p>
                      <p className="mt-1 max-w-40 truncate font-mono text-xs">
                        {event.aggregateId}
                      </p>
                    </td>
                    <td className="px-4 py-4">
                      <StatusBadge value={event.status} />
                    </td>
                    <td className="px-4 py-4">
                      {event.attempts} / {event.maxAttempts}
                    </td>
                    <td className="max-w-md px-4 py-4 text-xs text-muted-foreground">
                      <p>
                        Created {new Date(event.createdAt).toLocaleString()}
                      </p>
                      {event.completedAt && (
                        <p>
                          Completed{" "}
                          {new Date(event.completedAt).toLocaleString()}
                        </p>
                      )}
                      {event.lastError && (
                        <p className="mt-2 text-danger">{event.lastError}</p>
                      )}
                    </td>
                    <td className="px-4 py-4">
                      {["failed", "dead_letter"].includes(event.status) && (
                        <button
                          disabled={retry.isPending}
                          onClick={() => retry.mutate(event.id)}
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
