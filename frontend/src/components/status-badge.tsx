import { cn } from "@/lib/utils";

type Tone =
  | "danger"
  | "warning"
  | "success"
  | "information"
  | "accent"
  | "neutral";

const tones: Record<string, Tone> = {
  sev1: "danger",
  sev2: "warning",
  sev3: "information",
  sev4: "neutral",
  triggered: "danger",
  acknowledged: "warning",
  investigating: "information",
  mitigated: "success",
  resolved: "success",
  closed: "neutral",
  failed: "danger",
  dead_letter: "danger",
  cancelled: "neutral",
  pending: "warning",
  queued: "warning",
  processing: "information",
  running: "information",
  indexing: "information",
  completed: "success",
  indexed: "success",
  accepted: "success",
  published: "success",
  production: "success",
  draft: "neutral",
  archived: "neutral",
  retired: "neutral",
  deprecated: "warning",
  staging: "information",
  tier_1: "danger",
  tier_2: "warning",
  tier_3: "information",
  internal: "neutral",
};

export function StatusBadge({
  value,
  label,
  tone,
  className,
}: {
  value: string;
  label?: string;
  tone?: Tone;
  className?: string;
}) {
  return (
    <span
      className={cn("status-badge", className)}
      data-tone={tone ?? tones[value.toLowerCase()] ?? "neutral"}
    >
      {label ?? value.replaceAll("_", " ")}
    </span>
  );
}

export function badgeTone(value: string): Tone {
  return tones[value.toLowerCase()] ?? "neutral";
}
