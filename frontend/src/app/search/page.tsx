"use client";

import { useQuery } from "@tanstack/react-query";
import {
  BookOpen,
  FileSearch,
  History,
  AlertTriangle,
  Search as SearchIcon,
  Server,
  Siren,
} from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { StatusBadge } from "@/components/status-badge";
import { useAuth } from "@/components/auth-provider";
import { useCurrentUser } from "@/hooks/use-current-user";
import { listServices } from "@/lib/service-catalog-api";
import { searchKnowledge } from "@/lib/search-api";
import type {
  RetrievalMode,
  SearchMode,
  SearchResultType,
} from "@/types/search";

const resultTypes: { value: SearchResultType; label: string }[] = [
  { value: "incident", label: "Incidents" },
  { value: "service", label: "Services" },
  { value: "runbook", label: "Runbooks" },
  { value: "evidence", label: "Evidence" },
  { value: "timeline_event", label: "Timeline" },
];
export default function SearchPage() {
  return (
    <Suspense
      fallback={
        <AppShell>
          <div className="h-64 animate-pulse rounded-xl border bg-muted/40" />
        </AppShell>
      }
    >
      <SearchExperience />
    </Suspense>
  );
}
function SearchExperience() {
  const params = useSearchParams();
  const router = useRouter();
  const { accessToken } = useAuth();
  const currentUser = useCurrentUser();
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [type, setType] = useState<SearchResultType | "">(
    (params.get("type") as SearchResultType | null) ?? "",
  );
  const [serviceId, setServiceId] = useState(params.get("serviceId") ?? "");
  const [mode, setMode] = useState<SearchMode>(
    params.get("mode") === "semantic" ? "semantic" : "keyword",
  );
  const incidentId = params.get("incidentId") ?? "";
  const status = params.get("status") ?? "";
  const [submitted, setSubmitted] = useState(
    Boolean(query || type || serviceId || incidentId || status),
  );
  const services = useQuery({
    queryKey: ["services", "search-filter"],
    queryFn: () =>
      listServices(accessToken as string, { query: "", tier: "", status: "" }),
    enabled: Boolean(accessToken),
  });
  const results = useQuery({
    queryKey: [
      "search",
      query,
      mode,
      type,
      serviceId,
      incidentId,
      status,
      submitted,
    ],
    queryFn: () =>
      searchKnowledge(accessToken as string, {
        query,
        mode,
        fallback: true,
        type,
        serviceId,
        incidentId,
        status,
      }),
    enabled: Boolean(
      accessToken &&
        submitted &&
        (mode === "semantic"
          ? query.trim()
          : query.trim() || type || serviceId || incidentId || status),
    ),
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    const next = new URLSearchParams();
    if (query.trim()) next.set("q", query.trim());
    if (mode === "semantic") next.set("mode", mode);
    if (type) next.set("type", type);
    if (serviceId) next.set("serviceId", serviceId);
    if (incidentId) next.set("incidentId", incidentId);
    if (status) next.set("status", status);
    router.replace(`/search?${next}`);
    setSubmitted(true);
  }
  return (
    <AppShell>
      <div className="mx-auto max-w-5xl">
        <div>
          <p className="page-eyebrow">Investigation knowledge</p>
          <h1 className="page-title mt-2">Search</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Find operational knowledge by exact terms or conceptual similarity.
          </p>
        </div>
        <form
          onSubmit={submit}
          className="mt-7 rounded-2xl border bg-card p-4 shadow-sm"
        >
          <label className="flex items-center gap-3 rounded-xl border bg-background px-4">
            <SearchIcon size={20} className="text-muted-foreground" />
            <input
              autoFocus
              aria-label="Search investigation knowledge"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search symptoms, errors, remediation, or service names…"
              className="h-14 w-full bg-transparent text-base outline-none"
            />
            <button className="btn-primary shrink-0">Search</button>
          </label>
          <div className="mt-3 flex flex-wrap gap-3">
            <div
              aria-label="Search mode"
              className="flex h-10 rounded-lg border bg-background p-1"
            >
              {(["keyword", "semantic"] as SearchMode[]).map((value) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={mode === value}
                  onClick={() => {
                    setMode(value);
                    setSubmitted(Boolean(query.trim()) || value === "keyword");
                  }}
                  className={`rounded-md px-3 text-sm font-medium capitalize ${
                    mode === value
                      ? "bg-primary text-white"
                      : "text-muted-foreground"
                  }`}
                >
                  {value}
                </button>
              ))}
            </div>
            <select
              aria-label="Filter result type"
              value={type}
              onChange={(e) => {
                setType(e.target.value as SearchResultType | "");
                setSubmitted(true);
              }}
              className="h-10 rounded-lg border bg-background px-3 text-sm"
            >
              <option value="">All result types</option>
              {resultTypes.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter search service"
              value={serviceId}
              onChange={(e) => {
                setServiceId(e.target.value);
                setSubmitted(true);
              }}
              className="h-10 min-w-52 rounded-lg border bg-background px-3 text-sm"
            >
              <option value="">All services</option>
              {services.data?.items.map((service) => (
                <option key={service.id} value={service.id}>
                  {service.name}
                </option>
              ))}
            </select>
            {incidentId && (
              <span className="flex h-10 items-center rounded-lg border bg-primary/5 px-3 text-xs font-medium text-primary">
                Current incident context
              </span>
            )}
          </div>
        </form>
        <div className="mt-6">
          {results.data?.retrievalMode === "keyword_fallback" && (
            <div
              role="status"
              className="alert-warning mb-4 flex items-start gap-3"
            >
              <AlertTriangle
                className="mt-0.5 shrink-0 text-warning"
                size={18}
              />
              <div>
                <p className="font-medium">
                  Semantic index unavailable. Showing keyword fallback results.
                </p>
                {currentUser.data?.role === "admin" && (
                  <Link
                    href="/operations/semantic-index"
                    className="mt-1 inline-block font-medium text-primary hover:underline"
                  >
                    Review Semantic Index operations
                  </Link>
                )}
              </div>
            </div>
          )}
          {results.isLoading && (
            <div aria-label="Searching knowledge" className="space-y-3">
              {[1, 2, 3, 4].map((n) => (
                <div
                  key={n}
                  className="h-28 animate-pulse rounded-xl border bg-muted/40"
                />
              ))}
            </div>
          )}
          {results.isError && (
            <div role="alert" className="alert-danger p-6">
              <p className="font-medium">Search failed</p>
              <p className="mt-1 text-sm text-muted-foreground">
                {results.error.message}
              </p>
              {mode === "semantic" && currentUser.data?.role === "admin" && (
                <Link
                  href="/operations/semantic-index"
                  className="mt-3 inline-block text-sm font-medium text-primary hover:underline"
                >
                  Review Semantic Index operations
                </Link>
              )}
            </div>
          )}
          {!submitted && (
            <div className="rounded-xl border border-dashed p-12 text-center">
              <SearchIcon className="mx-auto text-muted-foreground" />
              <h2 className="mt-4 font-semibold">
                Search operational knowledge
              </h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Enter a keyword or select filters to begin.
              </p>
            </div>
          )}
          {results.data?.items.length === 0 && (
            <div className="rounded-xl border border-dashed p-12 text-center">
              <FileSearch className="mx-auto text-muted-foreground" />
              <h2 className="mt-4 font-semibold">No matching knowledge</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Try broader keywords or remove a filter.
              </p>
            </div>
          )}
          {results.data && results.data.items.length > 0 && (
            <>
              <p className="mb-3 text-sm text-muted-foreground">
                {results.data.total} result{results.data.total === 1 ? "" : "s"}
              </p>
              <div className="space-y-3">
                {results.data.items.map((item) => (
                  <Link
                    key={`${item.type}-${item.id}`}
                    href={item.entityUrl}
                    className="block rounded-xl border bg-card p-5 hover:border-primary/30 hover:bg-muted/20"
                  >
                    <div className="flex items-start gap-4">
                      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-muted text-muted-foreground">
                        <ResultIcon type={item.type} />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <StatusBadge value={item.type} tone="accent" />
                          <RetrievalBadge mode={item.retrievalMode} />
                          <span className="text-xs text-muted-foreground">
                            Matched {item.matchedField}
                          </span>
                        </div>
                        <h2 className="mt-2 font-semibold">{item.title}</h2>
                        <p className="mt-1 line-clamp-3 text-sm leading-6 text-muted-foreground">
                          {item.excerpt || "No preview available."}
                        </p>
                      </div>
                    </div>
                  </Link>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </AppShell>
  );
}
function RetrievalBadge({ mode }: { mode: RetrievalMode }) {
  const label =
    mode === "keyword_fallback"
      ? "Keyword fallback"
      : mode === "semantic"
        ? "Semantic"
        : "Keyword";
  return (
    <StatusBadge
      value={mode}
      label={label}
      tone={
        mode === "semantic"
          ? "information"
          : mode === "keyword_fallback"
            ? "warning"
            : "neutral"
      }
    />
  );
}
function ResultIcon({ type }: { type: SearchResultType }) {
  const Icon =
    type === "incident"
      ? Siren
      : type === "service"
        ? Server
        : type === "runbook"
          ? BookOpen
          : type === "timeline_event"
            ? History
            : FileSearch;
  return <Icon size={18} />;
}
