"use client";

import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  BookOpen,
  ExternalLink,
  Github,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { AppShell } from "@/components/app-shell";
import { StatusBadge } from "@/components/status-badge";
import { useAuth } from "@/components/auth-provider";
import { getService } from "@/lib/service-catalog-api";

export default function ServiceDetailPage() {
  const params = useParams<{ id: string }>();
  const { accessToken } = useAuth();
  const service = useQuery({
    queryKey: ["service", params.id],
    queryFn: () => getService(accessToken as string, params.id),
    enabled: Boolean(accessToken && params.id),
  });
  return (
    <AppShell>
      <Link
        href="/services"
        className="inline-flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft size={15} />
        Back to services
      </Link>
      {service.isLoading && (
        <div className="mt-6 h-72 animate-pulse rounded-2xl border bg-muted/40" />
      )}
      {service.isError && (
        <div role="alert" className="alert-danger mt-6 p-6">
          <p className="font-medium">Unable to load service</p>
          <p className="mt-1 text-sm text-muted-foreground">
            {service.error.message}
          </p>
        </div>
      )}
      {service.data && (
        <>
          <div className="mt-6 rounded-2xl border bg-card p-6 md:p-8">
            <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-start">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge value={service.data.tier} />
                  <StatusBadge value={service.data.lifecycleStatus} />
                </div>
                <h1 className="page-title mt-4">{service.data.name}</h1>
                <p className="mt-2 font-mono text-xs text-muted-foreground">
                  {service.data.slug}
                </p>
                <p className="mt-5 max-w-3xl text-sm leading-6 text-muted-foreground">
                  {service.data.description ?? "No description provided."}
                </p>
              </div>
              <div className="rounded-xl border bg-muted/30 p-4 sm:min-w-56">
                <p className="text-xs uppercase tracking-wide text-muted-foreground">
                  Owning team
                </p>
                <p className="mt-2 font-medium">
                  {service.data.owningTeam.name}
                </p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {service.data.owningTeam.description}
                </p>
              </div>
            </div>
            <div className="mt-8 grid gap-3 border-t pt-6 sm:grid-cols-2">
              {service.data.repositoryUrl && (
                <ExternalLinkCard
                  href={service.data.repositoryUrl}
                  icon={<Github size={18} />}
                  title="Repository"
                  detail="Source code and delivery configuration"
                />
              )}
              {service.data.runbookUrl && (
                <ExternalLinkCard
                  href={service.data.runbookUrl}
                  icon={<BookOpen size={18} />}
                  title="Runbook"
                  detail="Operational response procedures"
                />
              )}
            </div>
          </div>
          <section className="mt-5 rounded-2xl border border-dashed bg-card/40 p-8 text-center">
            <ShieldCheck className="mx-auto text-muted-foreground" />
            <h2 className="mt-4 font-semibold">
              Incidents will appear in Phase 3C
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Service history and operational context are intentionally not
              available yet.
            </p>
          </section>
        </>
      )}
    </AppShell>
  );
}

function ExternalLinkCard({
  href,
  icon,
  title,
  detail,
}: {
  href: string;
  icon: React.ReactNode;
  title: string;
  detail: string;
}) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="flex items-center gap-3 rounded-xl border p-4 transition hover:bg-muted/50"
    >
      <span className="grid h-10 w-10 place-items-center rounded-lg bg-muted text-muted-foreground">
        {icon}
      </span>
      <span>
        <span className="flex items-center gap-1.5 text-sm font-medium">
          {title}
          <ExternalLink size={12} />
        </span>
        <span className="text-xs text-muted-foreground">{detail}</span>
      </span>
    </a>
  );
}
