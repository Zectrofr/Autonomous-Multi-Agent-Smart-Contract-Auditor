/**
 * Process status pill (pipeline stages, jobs, review status). Not a verdict:
 * use VerdictBadge for outcomes. Failed / timed-out / skipped states use the
 * amber "unknown" styling because their downstream result is unknown.
 */
import type * as React from "react";
import { Check, CircleDashed, Hourglass, Loader2, SkipForward, TriangleAlert } from "lucide-react";
import { cn } from "@/lib/utils";

export type PillTone = "accent" | "neutral" | "unknown" | "active";

const toneClass: Record<PillTone, string> = {
  accent: "border-accent/40 bg-accent/10 text-accent",
  neutral: "border-border-strong text-fg-muted",
  unknown: "border-dashed border-unknown/70 bg-unknown/5 text-unknown-fg",
  active: "border-accent/60 bg-accent/15 text-accent",
};

const known: Record<string, { tone: PillTone; label: string; icon: React.ComponentType<{ className?: string }> }> = {
  running: { tone: "active", label: "Running", icon: Loader2 },
  ok: { tone: "accent", label: "Done", icon: Check },
  done: { tone: "accent", label: "Done", icon: Check },
  completed: { tone: "accent", label: "Completed", icon: Check },
  skipped: { tone: "neutral", label: "Skipped", icon: SkipForward },
  failed: { tone: "unknown", label: "Failed", icon: TriangleAlert },
  error: { tone: "unknown", label: "Error", icon: TriangleAlert },
  timeout: { tone: "unknown", label: "Timed out", icon: Hourglass },
  pending: { tone: "neutral", label: "Pending", icon: CircleDashed },
  queued: { tone: "neutral", label: "Queued", icon: CircleDashed },
};

export interface StatusPillProps {
  status: string | null | undefined;
  /** Override the label text. */
  label?: string;
  tone?: PillTone;
  className?: string;
}

export function StatusPill({ status, label, tone, className }: StatusPillProps) {
  const key = (status ?? "").toLowerCase();
  const k = known[key];
  const t = tone ?? k?.tone ?? (status ? "neutral" : "unknown");
  const Icon = k?.icon ?? CircleDashed;
  const text = label ?? k?.label ?? (status ? status : "Unknown");
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold leading-5",
        toneClass[t],
        className,
      )}
    >
      <Icon className={cn("h-3.5 w-3.5", key === "running" && "animate-spin motion-reduce:animate-none")} aria-hidden />
      {text}
    </span>
  );
}
