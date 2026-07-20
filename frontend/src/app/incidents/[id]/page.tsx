"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UseQueryResult } from "@tanstack/react-query";
import {
  ArrowLeft,
  BookOpen,
  Bot,
  ExternalLink,
  FilePlus2,
  Gavel,
  Link2,
  MessageSquareText,
  Server,
  X,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { FormEvent, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Dialog } from "@/components/dialog";
import { StatusBadge } from "@/components/status-badge";
import { useAuth } from "@/components/auth-provider";
import { useCurrentUser } from "@/hooks/use-current-user";
import {
  acceptGeneration,
  cancelGeneration,
  getGeneration,
  listArtifacts,
  requestBriefing,
} from "@/lib/ai-api";
import { publicEnvironment } from "@/config/environment";
import {
  getIncident,
  listIncidents,
  transitionIncident,
} from "@/lib/incidents-api";
import {
  addEvidence,
  addTimelineEvent,
  listEvidence,
  listTimeline,
} from "@/lib/investigation-api";
import {
  createRelatedIncident,
  listRelatedIncidents,
  listRunbooks,
} from "@/lib/knowledge-api";
import type { Incident, IncidentStatus } from "@/types/incidents";
import type {
  CreateEvidenceInput,
  EvidenceSourceType,
  TimelineEvent,
  TimelineEventKind,
} from "@/types/investigation";
import type { RelationshipType } from "@/types/knowledge";
import type { BriefingContent } from "@/types/ai";

const nextStatus: Partial<Record<IncidentStatus, IncidentStatus>> = {
  triggered: "acknowledged",
  acknowledged: "investigating",
  investigating: "mitigated",
  mitigated: "resolved",
  resolved: "closed",
};
const sourceTypes: EvidenceSourceType[] = [
  "log",
  "metric",
  "trace",
  "alert",
  "deploy",
  "runbook",
  "manual_note",
  "external_link",
];

export default function IncidentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { accessToken } = useAuth();
  const user = useCurrentUser();
  const client = useQueryClient();
  const [addingEvidence, setAddingEvidence] = useState(false);
  const [linkingIncident, setLinkingIncident] = useState(false);
  const incident = useQuery({
    queryKey: ["incident", id],
    queryFn: () => getIncident(accessToken as string, id),
    enabled: Boolean(accessToken && id),
  });
  const timeline = useQuery({
    queryKey: ["timeline", id],
    queryFn: () => listTimeline(accessToken as string, id),
    enabled: Boolean(accessToken && id),
  });
  const evidence = useQuery({
    queryKey: ["evidence", id],
    queryFn: () => listEvidence(accessToken as string, id),
    enabled: Boolean(accessToken && id),
  });
  const related = useQuery({
    queryKey: ["related-incidents", id],
    queryFn: () => listRelatedIncidents(accessToken as string, id),
    enabled: Boolean(accessToken && id),
  });
  const runbooks = useQuery({
    queryKey: ["relevant-runbooks", id],
    queryFn: () => listRunbooks(accessToken as string, { status: "published" }),
    enabled: Boolean(accessToken && incident.data),
  });
  const transition = useMutation({
    mutationFn: ({
      status,
      reason,
    }: {
      status: IncidentStatus;
      reason?: string;
    }) =>
      transitionIncident(accessToken as string, incident.data!, status, reason),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["incident", id] }),
        client.invalidateQueries({ queryKey: ["incidents"] }),
        client.invalidateQueries({ queryKey: ["timeline", id] }),
      ]);
    },
  });
  const canManage =
    user.data?.role === "admin" || user.data?.role === "responder";
  return (
    <AppShell>
      {incident.isLoading && <Loading />}
      {incident.isError && (
        <ErrorState
          title="Unable to load incident"
          message={incident.error.message}
        />
      )}{" "}
      {incident.data && (
        <>
          <Link
            href="/incidents"
            className="inline-flex items-center gap-2 text-sm text-muted-foreground"
          >
            <ArrowLeft size={15} />
            Back to incidents
          </Link>
          <IncidentHeader
            incident={incident.data}
            canManage={canManage}
            pending={transition.isPending}
            onTransition={(status, reason) =>
              transition.mutate({ status, reason })
            }
          />
          {transition.isError && (
            <p role="alert" className="mt-4 text-sm text-danger">
              {transition.error.message}
            </p>
          )}
          {transition.isSuccess && (
            <p role="status" className="alert-success mt-4">
              Incident status updated and recorded in the timeline.
            </p>
          )}
          <nav
            aria-label="Incident workspace sections"
            className="sticky top-16 z-[5] mt-6 flex gap-2 overflow-x-auto border-y bg-background/95 py-3 backdrop-blur"
          >
            {[
              ["Investigation", "#investigation"],
              ["Evidence", "#evidence"],
              ["Knowledge", "#knowledge"],
              ["AI Briefing", "#ai-briefing"],
            ].map(([label, href]) => (
              <a
                key={href}
                href={href}
                className="btn-secondary whitespace-nowrap px-3 py-1.5"
              >
                {label}
              </a>
            ))}
          </nav>
          <div className="mt-8 grid gap-5 lg:grid-cols-[1.65fr_1fr]">
            <section className="rounded-xl border bg-card p-5">
              <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Overview
              </p>
              <h2 className="mt-3 font-semibold">Current impact</h2>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">
                {incident.data.impact ?? "Impact has not been documented."}
              </p>
              <dl className="mt-5 grid gap-4 border-t pt-4 text-sm sm:grid-cols-3">
                <Detail
                  label="Started"
                  value={new Date(incident.data.startedAt).toLocaleString()}
                />
                <Detail
                  label="Detected"
                  value={new Date(incident.data.detectedAt).toLocaleString()}
                />
                <Detail
                  label="Commander"
                  value={
                    incident.data.commanderUserId ? "Assigned" : "Not assigned"
                  }
                />
              </dl>
            </section>
            <section className="rounded-xl border bg-card p-5">
              <div className="flex items-center gap-2">
                <Server size={17} className="text-primary" />
                <h2 className="font-semibold">Affected services</h2>
              </div>
              <div className="mt-4 space-y-2">
                {incident.data.affectedServices.length ? (
                  incident.data.affectedServices.map(({ service, impact }) => (
                    <Link
                      href={`/services/${service.id}`}
                      key={service.id}
                      className="block rounded-lg border p-3 hover:bg-muted/40"
                    >
                      <p className="text-sm font-medium">{service.name}</p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {impact ?? service.owningTeam.name}
                      </p>
                    </Link>
                  ))
                ) : (
                  <p className="text-sm text-muted-foreground">
                    No affected services recorded.
                  </p>
                )}
              </div>
            </section>
          </div>
          <div id="investigation" className="scroll-mt-36 pt-5">
            <TimelinePanel
              incidentId={id}
              token={accessToken as string}
              canManage={canManage}
              query={timeline}
            />
          </div>
          <div id="evidence" className="scroll-mt-36 pt-5">
            <EvidencePanel
              items={evidence.data}
              loading={evidence.isLoading}
              error={evidence.error?.message}
              canManage={canManage}
              onAdd={() => setAddingEvidence(true)}
            />
          </div>
          <div id="knowledge" className="scroll-mt-36">
            <KnowledgePanel
              incident={incident.data}
              runbooks={runbooks}
              related={related}
              canManage={canManage}
              onLink={() => setLinkingIncident(true)}
            />
          </div>
          <div id="ai-briefing" className="scroll-mt-36">
            <AIBriefingPanel
              incidentId={id}
              token={accessToken as string}
              canManage={canManage}
            />
          </div>
          {addingEvidence && (
            <EvidenceDialog
              incident={incident.data}
              token={accessToken as string}
              onClose={() => setAddingEvidence(false)}
            />
          )}
          {linkingIncident && (
            <RelatedIncidentDialog
              incident={incident.data}
              token={accessToken as string}
              onClose={() => setLinkingIncident(false)}
            />
          )}
        </>
      )}
    </AppShell>
  );
}

function AIBriefingPanel({
  incidentId,
  token,
  canManage,
}: {
  incidentId: string;
  token: string;
  canManage: boolean;
}) {
  const client = useQueryClient();
  const generationAllowed =
    canManage &&
    (!publicEnvironment.isDemo || publicEnvironment.allowDemoAiGeneration);
  const [generationId, setGenerationId] = useState<string | null>(null);
  const generation = useQuery({
    queryKey: ["ai-generation", generationId],
    queryFn: () => getGeneration(token, generationId as string),
    enabled: Boolean(generationId),
    refetchInterval: (query) =>
      ["queued", "running"].includes(query.state.data?.status ?? "")
        ? 1000
        : false,
  });
  const artifacts = useQuery({
    queryKey: ["incident-artifacts", incidentId],
    queryFn: () => listArtifacts(token, incidentId),
    enabled: Boolean(token),
  });
  const create = useMutation({
    mutationFn: () => requestBriefing(token, incidentId),
    onSuccess: (value) => setGenerationId(value.id),
  });
  const accept = useMutation({
    mutationFn: () => acceptGeneration(token, generationId as string),
    onSuccess: async () =>
      client.invalidateQueries({
        queryKey: ["incident-artifacts", incidentId],
      }),
  });
  const cancel = useMutation({
    mutationFn: () => cancelGeneration(token, generationId as string),
    onSuccess: (value) =>
      client.setQueryData(["ai-generation", generationId], value),
  });
  const item = generation.data;
  const isAccepted = Boolean(
    generationId &&
      artifacts.data?.some(
        (artifact) => artifact.acceptedGenerationId === generationId,
      ),
  );
  return (
    <section className="mt-5 rounded-xl border bg-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <span className="grid h-9 w-9 place-items-center rounded-lg bg-primary/10 text-primary">
            <Bot size={18} />
          </span>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-semibold">AI investigation briefing</h2>
              <StatusBadge value="draft" label="Human-reviewed draft" />
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              Grounded in cited incident data. It cannot change incident state
              or take actions.
            </p>
          </div>
        </div>
        {generationAllowed &&
          (!item || ["failed", "cancelled"].includes(item.status)) && (
            <button
              onClick={() => create.mutate()}
              disabled={create.isPending}
              className="btn-primary"
            >
              {item?.status === "failed"
                ? "Retry briefing"
                : "Generate briefing"}
            </button>
          )}
      </div>
      {canManage && !generationAllowed && (
        <p className="alert-information mt-4 p-3 text-sm">
          Live generation is disabled for the shared portfolio demo. Accepted,
          cited briefing artifacts remain available below.
        </p>
      )}
      {(create.isError ||
        generation.isError ||
        accept.isError ||
        cancel.isError) && (
        <p role="alert" className="mt-4 text-sm text-danger">
          {create.error?.message ??
            generation.error?.message ??
            accept.error?.message ??
            cancel.error?.message}
        </p>
      )}
      {item && (
        <div className="mt-5 border-t pt-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-sm">
              <StatusBadge value={item.status} />
              <span className="text-muted-foreground">
                {item.provider} · {item.model}
              </span>
            </div>
            {canManage && ["queued", "running"].includes(item.status) && (
              <button
                onClick={() => cancel.mutate()}
                className="btn-secondary px-3 py-1.5 text-xs"
              >
                Cancel
              </button>
            )}
          </div>
          {["queued", "running"].includes(item.status) && (
            <div
              aria-label="Generating AI briefing"
              className="mt-4 h-24 animate-pulse rounded-lg bg-muted/50"
            />
          )}
          {item.status === "failed" && (
            <div className="alert-danger mt-4">
              <p className="font-medium">Briefing generation failed</p>
              <p className="mt-1 text-sm text-muted-foreground">
                {item.errorMessage}
              </p>
            </div>
          )}
          {item.status === "completed" && item.draftContent && (
            <>
              {item.warnings.map((warning) => (
                <p key={warning} className="alert-warning mt-4 p-3">
                  {warning}
                </p>
              ))}
              <BriefingSections content={item.draftContent} />
              <dl className="mt-5 grid gap-3 rounded-lg bg-muted/40 p-3 text-xs sm:grid-cols-4">
                <Detail label="Provider" value={item.provider} />
                <Detail label="Model" value={item.model} />
                <Detail label="Prompt" value={item.promptVersion} />
                <Detail
                  label="Generated"
                  value={new Date(
                    item.completedAt ?? item.createdAt,
                  ).toLocaleString()}
                />
              </dl>
              <div className="mt-5">
                <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  Cited sources
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {item.citations.map((citation) => (
                    <Link
                      key={citation.id}
                      href={citation.entityUrl}
                      title={citation.excerpt}
                      className="rounded-full border px-3 py-1.5 text-xs font-medium text-primary underline-offset-2 outline-none hover:border-primary/50 hover:underline focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      {citation.citationLabel}
                    </Link>
                  ))}
                </div>
              </div>
              {canManage && !isAccepted && (
                <button
                  onClick={() => accept.mutate()}
                  disabled={accept.isPending}
                  className="btn-primary mt-5"
                >
                  Accept as incident artifact
                </button>
              )}
              {isAccepted && (
                <p className="alert-success mt-5">
                  Accepted as an incident artifact
                </p>
              )}
            </>
          )}
        </div>
      )}
      {artifacts.data && artifacts.data.length > 0 && (
        <div className="mt-6 border-t pt-5">
          <h3 className="font-semibold">Accepted briefing artifacts</h3>
          <div className="mt-3 space-y-3">
            {artifacts.data.map((artifact, index) => {
              const citations = Array.isArray(artifact.content.citations)
                ? (
                    artifact.content.citations as Array<{
                      label?: string;
                      entityUrl?: string;
                    }>
                  ).filter((citation) => citation.label && citation.entityUrl)
                : [];
              const metadata = (
                <p className="mt-2 text-xs text-muted-foreground">
                  Version {artifact.version} · Accepted{" "}
                  {new Date(artifact.createdAt).toLocaleString()} by{" "}
                  {artifact.acceptedByDisplayName ?? "Authorized responder"}
                </p>
              );
              if (index === 0)
                return (
                  <article key={artifact.id} className="rounded-lg border p-4">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-medium">{artifact.title}</p>
                      <StatusBadge value="accepted" label="Newest accepted" />
                    </div>
                    {metadata}
                    <p className="mt-3 text-sm leading-6 text-muted-foreground">
                      {artifact.content.executiveSummary ?? "Accepted briefing"}
                    </p>
                    {citations.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-2">
                        {citations.map((citation) => (
                          <Link
                            key={citation.entityUrl}
                            href={citation.entityUrl as string}
                            className="rounded-full border px-3 py-1.5 text-xs font-medium text-primary"
                          >
                            {citation.label}
                          </Link>
                        ))}
                      </div>
                    )}
                  </article>
                );
              return (
                <details key={artifact.id} className="rounded-lg border p-4">
                  <summary className="cursor-pointer text-sm font-medium outline-none focus-visible:ring-2 focus-visible:ring-primary">
                    {artifact.title} · Version {artifact.version}
                  </summary>
                  {metadata}
                  <p className="mt-3 text-sm leading-6 text-muted-foreground">
                    {artifact.content.executiveSummary ?? "Accepted briefing"}
                  </p>
                </details>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}

function BriefingSections({ content }: { content: BriefingContent }) {
  const sections: [string, string | string[] | undefined][] = [
    ["Executive summary", content.executiveSummary],
    ["Technical summary", content.technicalSummary],
    ["Current status", content.currentStatus],
    ["Likely contributing factors", content.likelyContributingFactors],
    ["Timeline highlights", content.timelineHighlights],
    ["Evidence summary", content.evidenceSummary],
    ["Relevant runbooks", content.relevantRunbooks],
    ["Related incidents", content.relatedIncidents],
    ["Open questions", content.openQuestions],
    ["Suggested next steps", content.suggestedNextSteps],
  ];
  return (
    <div className="mt-5 grid gap-4 md:grid-cols-2">
      {sections
        .filter(([, value]) => value && (!Array.isArray(value) || value.length))
        .map(([label, value]) => (
          <div key={label} className="rounded-lg border p-4">
            <h3 className="text-sm font-semibold">{label}</h3>
            {Array.isArray(value) ? (
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted-foreground">
                {value.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-sm leading-6 text-muted-foreground">
                {value}
              </p>
            )}
          </div>
        ))}
    </div>
  );
}

function IncidentHeader({
  incident,
  canManage,
  pending,
  onTransition,
}: {
  incident: Incident;
  canManage: boolean;
  pending: boolean;
  onTransition: (status: IncidentStatus, reason?: string) => void;
}) {
  return (
    <header className="mt-5 flex flex-col justify-between gap-5 border-b pb-7 md:flex-row md:items-start">
      <div>
        <div className="flex items-center gap-2">
          <span className="font-mono text-sm text-muted-foreground">
            INC-{incident.number}
          </span>
          <StatusBadge value={incident.severity} />
          <StatusBadge value={incident.status} />
        </div>
        <h1 className="display-heading mt-3">{incident.title}</h1>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
          {incident.description ?? incident.impact}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Link
          href={`/search?incidentId=${incident.id}&mode=semantic`}
          className="btn-secondary"
        >
          Search related knowledge
        </Link>
        {canManage && (
          <>
            {nextStatus[incident.status] && (
              <button
                disabled={pending}
                onClick={() => onTransition(nextStatus[incident.status]!)}
                className="btn-primary"
              >
                Mark {nextStatus[incident.status]}
              </button>
            )}
            {["resolved", "closed"].includes(incident.status) && (
              <button
                onClick={() => {
                  const reason = window.prompt("Reason for reopening");
                  if (reason) onTransition("investigating", reason);
                }}
                className="btn-secondary"
              >
                Reopen incident
              </button>
            )}
          </>
        )}
      </div>
    </header>
  );
}

function TimelinePanel({
  incidentId,
  token,
  canManage,
  query,
}: {
  incidentId: string;
  token: string;
  canManage: boolean;
  query: UseQueryResult<TimelineEvent[], Error>;
}) {
  const client = useQueryClient();
  const [kind, setKind] = useState<"note" | "decision">("note");
  const [message, setMessage] = useState("");
  const mutation = useMutation({
    mutationFn: () => addTimelineEvent(token, incidentId, kind, message),
    onSuccess: async () => {
      setMessage("");
      await client.invalidateQueries({ queryKey: ["timeline", incidentId] });
    },
  });
  return (
    <section className="rounded-xl border bg-card">
      <div className="border-b p-5">
        <h2 className="font-semibold">Investigation timeline</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          A chronological, append-only record of the response.
        </p>
      </div>
      {canManage && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            mutation.mutate();
          }}
          className="border-b bg-muted/20 p-4"
        >
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setKind("note")}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium ${kind === "note" ? "bg-primary text-white" : "border bg-background"}`}
            >
              <MessageSquareText className="mr-1 inline" size={14} />
              Note
            </button>
            <button
              type="button"
              onClick={() => setKind("decision")}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium ${kind === "decision" ? "bg-primary text-white" : "border bg-background"}`}
            >
              <Gavel className="mr-1 inline" size={14} />
              Decision
            </button>
          </div>
          <textarea
            aria-label={`Add ${kind}`}
            required
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            rows={3}
            placeholder={
              kind === "note"
                ? "Record an observation or investigation update…"
                : "Document a decision and its rationale…"
            }
            className="mt-3 w-full rounded-lg border bg-background p-3 text-sm outline-none focus:ring-2 focus:ring-primary/30"
          />
          <div className="mt-2 flex justify-between">
            <span className="text-xs text-muted-foreground">
              Entries cannot be edited or deleted.
            </span>
            <button
              disabled={mutation.isPending}
              className="btn-primary px-3 py-1.5 text-xs"
            >
              Add {kind}
            </button>
          </div>
          {mutation.isError && (
            <p role="alert" className="mt-2 text-xs text-danger">
              {mutation.error.message}
            </p>
          )}
        </form>
      )}
      <div className="p-5">
        {query.isLoading && <LoadingRows label="Loading timeline" />}
        {query.isError && (
          <ErrorState
            title="Unable to load timeline"
            message={query.error.message}
          />
        )}{" "}
        {query.data?.length === 0 && (
          <Empty
            title="No investigation activity yet"
            detail="Notes, decisions, and lifecycle changes will appear here."
          />
        )}
        {query.data && query.data.length > 0 && (
          <ol className="relative ml-2 border-l">
            {query.data.map((event) => (
              <li key={event.id} className="relative ml-5 pb-7 last:pb-0">
                <span className="absolute -left-[27px] top-1 h-3 w-3 rounded-full border-2 border-background bg-primary" />
                <div className="flex flex-wrap items-center gap-2">
                  <EventBadge kind={event.kind} />
                  <time className="text-xs text-muted-foreground">
                    {new Date(event.occurredAt).toLocaleString()}
                  </time>
                </div>
                <p className="mt-2 text-sm leading-6">{event.message}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {event.actorDisplayName ?? "System"}
                  {typeof event.metadata.reason === "string" &&
                    ` · Reason: ${event.metadata.reason}`}
                </p>
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}

function EvidencePanel({
  items,
  loading,
  error,
  canManage,
  onAdd,
}: {
  items: Awaited<ReturnType<typeof listEvidence>> | undefined;
  loading: boolean;
  error?: string;
  canManage: boolean;
  onAdd: () => void;
}) {
  return (
    <section className="rounded-xl border bg-card">
      <div className="flex items-start justify-between border-b p-5">
        <div>
          <h2 className="font-semibold">Evidence</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Structured artifacts supporting the investigation.
          </p>
        </div>
        {canManage && (
          <button onClick={onAdd} className="btn-secondary px-3 py-2 text-xs">
            <FilePlus2 size={14} />
            Add
          </button>
        )}
      </div>
      <div className="space-y-3 p-5">
        {loading && <LoadingRows label="Loading evidence" />}
        {error && (
          <ErrorState title="Unable to load evidence" message={error} />
        )}{" "}
        {items?.length === 0 && (
          <Empty
            title="No evidence collected"
            detail="Attach the first investigation artifact."
          />
        )}
        {items?.map((item) => (
          <article key={item.id} className="rounded-lg border p-4">
            <div className="flex items-center justify-between gap-3">
              <StatusBadge value={item.sourceType} tone="neutral" />
              <time className="text-xs text-muted-foreground">
                {new Date(item.occurredAt ?? item.createdAt).toLocaleString()}
              </time>
            </div>
            <h3 className="mt-3 text-sm font-semibold">{item.title}</h3>
            <p className="mt-1 line-clamp-3 text-sm leading-5 text-muted-foreground">
              {item.content}
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
              {item.service && <span>{item.service.name}</span>}
              <span>Added by {item.createdByDisplayName}</span>
              {item.externalUrl && (
                <a
                  href={item.externalUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-primary"
                >
                  Open source
                  <ExternalLink size={12} />
                </a>
              )}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

function KnowledgePanel({
  incident,
  runbooks,
  related,
  canManage,
  onLink,
}: {
  incident: Incident;
  runbooks: UseQueryResult<Awaited<ReturnType<typeof listRunbooks>>, Error>;
  related: UseQueryResult<
    Awaited<ReturnType<typeof listRelatedIncidents>>,
    Error
  >;
  canManage: boolean;
  onLink: () => void;
}) {
  const affectedIds = new Set(
    incident.affectedServices.map(({ service }) => service.id),
  );
  const relevant =
    runbooks.data?.items.filter(
      (runbook) => runbook.service && affectedIds.has(runbook.service.id),
    ) ?? [];
  return (
    <div className="mt-5 grid gap-5 lg:grid-cols-2">
      <section className="rounded-xl border bg-card">
        <div className="border-b p-5">
          <div className="flex items-center gap-2">
            <BookOpen size={17} className="text-primary" />
            <h2 className="font-semibold">Relevant runbooks</h2>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Published procedures for affected services.
          </p>
        </div>
        <div className="space-y-3 p-5">
          {runbooks.isLoading && <LoadingRows label="Loading runbooks" />}
          {runbooks.isError && (
            <ErrorState
              title="Unable to load runbooks"
              message={runbooks.error.message}
            />
          )}
          {!runbooks.isLoading && relevant.length === 0 && (
            <Empty
              title="No relevant runbooks"
              detail="No published procedures match the affected services."
            />
          )}
          {relevant.map((runbook) => (
            <Link
              key={runbook.id}
              href={`/runbooks/${runbook.id}`}
              className="block rounded-lg border p-4 hover:bg-muted/40"
            >
              <div className="flex items-center justify-between gap-3">
                <p className="text-sm font-semibold">{runbook.title}</p>
                <StatusBadge value="published" label={`v${runbook.version}`} />
              </div>
              <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">
                {runbook.summary}
              </p>
              <p className="mt-2 text-xs text-muted-foreground">
                {runbook.service?.name}
              </p>
            </Link>
          ))}
        </div>
      </section>
      <section className="rounded-xl border bg-card">
        <div className="flex items-start justify-between border-b p-5">
          <div>
            <div className="flex items-center gap-2">
              <Link2 size={17} className="text-primary" />
              <h2 className="font-semibold">Related incidents</h2>
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              Manually curated historical context.
            </p>
          </div>
          {canManage && (
            <button
              onClick={onLink}
              className="btn-secondary px-3 py-2 text-xs"
            >
              Link incident
            </button>
          )}
        </div>
        <div className="space-y-3 p-5">
          {related.isLoading && (
            <LoadingRows label="Loading related incidents" />
          )}
          {related.isError && (
            <ErrorState
              title="Unable to load related incidents"
              message={related.error.message}
            />
          )}
          {related.data?.length === 0 && (
            <Empty
              title="No related incidents"
              detail="Link a previous incident with useful investigation context."
            />
          )}
          {related.data?.map((link) => (
            <Link
              key={link.id}
              href={`/incidents/${link.relatedIncident.id}`}
              className="block rounded-lg border p-4 hover:bg-muted/40"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs text-muted-foreground">
                  INC-{link.relatedIncident.number}
                </span>
                <StatusBadge value={link.relationshipType} tone="neutral" />
              </div>
              <p className="mt-2 text-sm font-semibold">
                {link.relatedIncident.title}
              </p>
              {link.note && (
                <p className="mt-1 text-sm text-muted-foreground">
                  {link.note}
                </p>
              )}
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}

function RelatedIncidentDialog({
  incident,
  token,
  onClose,
}: {
  incident: Incident;
  token: string;
  onClose: () => void;
}) {
  const client = useQueryClient();
  const candidates = useQuery({
    queryKey: ["incidents", "related-picker"],
    queryFn: () =>
      listIncidents(token, { query: "", severity: "", status: "" }),
  });
  const [relatedIncidentId, setRelatedIncidentId] = useState("");
  const [relationshipType, setRelationshipType] =
    useState<RelationshipType>("similar");
  const [note, setNote] = useState("");
  const mutation = useMutation({
    mutationFn: () =>
      createRelatedIncident(token, incident.id, {
        relatedIncidentId,
        relationshipType,
        note: note || undefined,
      }),
    onSuccess: async () => {
      await client.invalidateQueries({
        queryKey: ["related-incidents", incident.id],
      });
      onClose();
    },
  });
  return (
    <Dialog onClose={onClose} labelledBy="related-incident-title">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          mutation.mutate();
        }}
        className="modal-panel w-full max-w-lg rounded-xl p-5 sm:p-6"
      >
        <div className="flex justify-between">
          <div>
            <h2 id="related-incident-title" className="text-xl font-semibold">
              Link related incident
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Add directional historical context to this incident.
            </p>
          </div>
          <button
            type="button"
            aria-label="Close related incident form"
            onClick={onClose}
          >
            <X />
          </button>
        </div>
        <div className="mt-6 space-y-4">
          <Field label="Related incident">
            <select
              required
              value={relatedIncidentId}
              onChange={(event) => setRelatedIncidentId(event.target.value)}
            >
              <option value="">Select an incident</option>
              {candidates.data?.items
                .filter((item) => item.id !== incident.id)
                .map((item) => (
                  <option key={item.id} value={item.id}>
                    INC-{item.number} · {item.title}
                  </option>
                ))}
            </select>
          </Field>
          <Field label="Relationship">
            <select
              value={relationshipType}
              onChange={(event) =>
                setRelationshipType(event.target.value as RelationshipType)
              }
            >
              {[
                "similar",
                "duplicate",
                "regression",
                "caused_by",
                "follow_up",
              ].map((value) => (
                <option key={value} value={value}>
                  {value.replace("_", " ")}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Note">
            <textarea
              rows={3}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Why is this incident relevant?"
            />
          </Field>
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
          <button className="btn-primary">Link incident</button>
        </div>
      </form>
    </Dialog>
  );
}

function EvidenceDialog({
  incident,
  token,
  onClose,
}: {
  incident: Incident;
  token: string;
  onClose: () => void;
}) {
  const client = useQueryClient();
  const [form, setForm] = useState<CreateEvidenceInput>({
    sourceType: "manual_note",
    title: "",
    content: "",
  });
  const mutation = useMutation({
    mutationFn: () => addEvidence(token, incident.id, form),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["evidence", incident.id] }),
        client.invalidateQueries({ queryKey: ["timeline", incident.id] }),
      ]);
      onClose();
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    mutation.mutate();
  }
  return (
    <Dialog onClose={onClose} labelledBy="add-evidence-title">
      <form
        onSubmit={submit}
        className="modal-panel max-h-[92vh] w-full max-w-xl overflow-y-auto rounded-xl p-5 sm:p-6"
      >
        <div className="flex justify-between">
          <div>
            <h2 id="add-evidence-title" className="text-xl font-semibold">
              Add evidence
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Capture a relevant investigation artifact.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close add evidence form"
          >
            <X />
          </button>
        </div>
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          <Field label="Source type">
            <select
              value={form.sourceType}
              onChange={(e) =>
                setForm({
                  ...form,
                  sourceType: e.target.value as EvidenceSourceType,
                })
              }
            >
              {sourceTypes.map((type) => (
                <option key={type} value={type}>
                  {type.replace("_", " ")}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Associated service">
            <select
              value={form.serviceId ?? ""}
              onChange={(e) =>
                setForm({ ...form, serviceId: e.target.value || undefined })
              }
            >
              <option value="">None</option>
              {incident.affectedServices.map(({ service }) => (
                <option key={service.id} value={service.id}>
                  {service.name}
                </option>
              ))}
            </select>
          </Field>
          <div className="sm:col-span-2">
            <Field label="Title">
              <input
                required
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
              />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Content">
              <textarea
                required
                rows={4}
                value={form.content}
                onChange={(e) => setForm({ ...form, content: e.target.value })}
              />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="External URL">
              <input
                type="url"
                value={form.externalUrl ?? ""}
                onChange={(e) =>
                  setForm({ ...form, externalUrl: e.target.value || undefined })
                }
                placeholder="https://…"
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
          <button disabled={mutation.isPending} className="btn-primary">
            {mutation.isPending ? "Adding…" : "Add evidence"}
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
      <dd className="mt-1">{value}</dd>
    </div>
  );
}
function EventBadge({ kind }: { kind: TimelineEventKind }) {
  return (
    <span className="rounded-md border bg-background px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
      {kind.replace("_", " ")}
    </span>
  );
}
function Loading() {
  return (
    <div
      aria-label="Loading incident"
      className="h-64 animate-pulse rounded-xl border bg-muted/40"
    />
  );
}
function LoadingRows({ label }: { label: string }) {
  return (
    <div aria-label={label} className="space-y-3">
      {[1, 2, 3].map((n) => (
        <div key={n} className="h-20 animate-pulse rounded-lg bg-muted/50" />
      ))}
    </div>
  );
}
function Empty({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="rounded-lg border border-dashed p-8 text-center">
      <p className="text-sm font-medium">{title}</p>
      <p className="mt-1 text-xs text-muted-foreground">{detail}</p>
    </div>
  );
}
function ErrorState({ title, message }: { title: string; message: string }) {
  return (
    <div role="alert" className="alert-danger">
      <p className="text-sm font-medium">{title}</p>
      <p className="mt-1 text-xs text-muted-foreground">{message}</p>
    </div>
  );
}
