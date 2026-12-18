/**
 * Verdict display with honest semantics.
 *
 *  CONFIRMED                -> accent, filled, shield-check icon
 *  UNCONFIRMED              -> "No violation established" (neutral outline, never green, never "safe")
 *  VERIFIED_NEGATIVE_SCOPE  -> "Verified negative (scoped)" (neutral outline)
 *  no verdict               -> amber dashed outline with unknown wording:
 *                              "Not tested", "Not testable", "Unknown (timeout)", ...
 *
 * Untested, failed or timed-out work is unknown. It is never displayed as negative.
 */
import type * as React from "react";
import { CircleDashed, CircleSlash, Hourglass, ShieldCheck, ShieldQuestion, Minus, Info } from "lucide-react";
import type { ExecutionStatus, ReasonCode, Verdict } from "@/lib/api";
import { cn } from "@/lib/utils";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { VERDICT_LABELS, verdictCodes } from "@/lib/verdicts";

export type VerdictKind = "confirmed" | "no-violation" | "scoped-negative" | "unknown";

export interface VerdictDescription {
  kind: VerdictKind;
  label: string;
  /** One-sentence explanation suitable for a tooltip. */
  explanation: string;
  /** Short plain-words reason for an unknown or qualified outcome ("timeout", "not testable", ...). */
  detail?: string;
  /** Raw codes, e.g. "UNCONFIRMED / NO_VIOLATION_ESTABLISHED" (tooltips and detail lines). */
  codes: string;
}

const UNKNOWN_BY_STATUS: Partial<Record<string, { label: string; explanation: string }>> = {
  TIMEOUT: { label: "Unknown (timeout)", explanation: "The attempt ran out of time. Nothing was established either way." },
  TIME_BUDGET_EXCEEDED: {
    label: "Unknown (timeout)",
    explanation: "The time budget was exceeded. Nothing was established either way.",
  },
  BUILD_ERROR: { label: "Unknown (build failed)", explanation: "The test did not compile, so it was never run." },
  COMPILATION_FAILED: { label: "Unknown (build failed)", explanation: "The test did not compile, so it was never run." },
  INFRA_ERROR: {
    label: "Unknown (environment failure)",
    explanation: "The execution environment failed. The result is unknown.",
  },
  ENVIRONMENT_FAILURE: {
    label: "Unknown (environment failure)",
    explanation: "The execution environment failed. The result is unknown.",
  },
  UNSUPPORTED: { label: "Not testable", explanation: "This target is outside what the verifier can execute." },
  UNSUPPORTED_TARGET: { label: "Not testable", explanation: "This target is outside what the verifier can execute." },
  REJECTED: { label: "Unknown (policy rejected)", explanation: "The attempt was rejected by policy before running." },
  POLICY_REJECTED: {
    label: "Unknown (policy rejected)",
    explanation: "The attempt was rejected by policy before running.",
  },
  NOT_TESTED: { label: "Not tested", explanation: "No attempt was run. Untested means unknown, not safe." },
  NOT_SCHEDULED: {
    label: "Not tested",
    explanation: "Ranked but not scheduled within the budget. Untested means unknown, not safe.",
  },
};

function fromTestStatus(testStatus: string | null | undefined): { label: string; explanation: string } | null {
  if (!testStatus) return null;
  const t = testStatus.toLowerCase().replace(/[\s-]+/g, "_");
  if (t.includes("not_testable") || t.includes("untestable") || t.includes("unsupported"))
    return UNKNOWN_BY_STATUS.UNSUPPORTED!;
  if (t.includes("timeout")) return UNKNOWN_BY_STATUS.TIMEOUT!;
  if (t.includes("fail") || t.includes("error"))
    return { label: "Unknown (failed)", explanation: "The attempt failed before a result was established." };
  if (t.includes("not_tested") || t.includes("untested") || t.includes("ranked") || t.includes("pending"))
    return UNKNOWN_BY_STATUS.NOT_TESTED!;
  return null;
}

export function describeVerdict(input: {
  verdict?: Verdict | string | null;
  execution_status?: ExecutionStatus | string | null;
  reason_code?: ReasonCode | string | null;
  testStatus?: string | null;
}): VerdictDescription {
  const { verdict, execution_status, reason_code, testStatus } = input;
  const codes = verdictCodes({ verdict, execution_status, reason_code });
  if (verdict === "CONFIRMED")
    return {
      kind: "confirmed",
      label: VERDICT_LABELS.CONFIRMED,
      explanation: "Property violation established by the independent oracle and reproduced in a fresh replay.",
      codes,
    };
  if (verdict === "UNCONFIRMED") {
    const detail =
      reason_code === "EVIDENCE_INCOMPLETE"
        ? "evidence incomplete"
        : reason_code === "EVIDENCE_CONTRADICTION"
          ? "evidence contradictory"
          : undefined;
    return {
      kind: "no-violation",
      label: VERDICT_LABELS.UNCONFIRMED,
      detail,
      explanation: `No violation was established within the budget. This is not a safety claim.${
        detail ? ` The evidence was ${detail === "evidence incomplete" ? "incomplete" : "contradictory"}.` : ""
      }`,
      codes,
    };
  }
  if (verdict === "VERIFIED_NEGATIVE_SCOPE")
    return {
      kind: "scoped-negative",
      label: VERDICT_LABELS.VERIFIED_NEGATIVE_SCOPE,
      explanation: "Reviewed negative, valid only within the stated scope.",
      codes,
    };
  const byStatus =
    (reason_code && UNKNOWN_BY_STATUS[reason_code]) ||
    (execution_status && execution_status !== "COMPLETED" && UNKNOWN_BY_STATUS[execution_status]) ||
    fromTestStatus(testStatus);
  if (byStatus)
    return { kind: "unknown", label: VERDICT_LABELS.none, detail: byStatus.label, explanation: byStatus.explanation, codes };
  return {
    kind: "unknown",
    label: VERDICT_LABELS.none,
    detail: verdict ? String(verdict).toLowerCase() : undefined,
    explanation: "No verdict is recorded. Unknown is not negative and not safe.",
    codes,
  };
}

const kindStyle: Record<VerdictKind, string> = {
  confirmed: "border-transparent bg-accent text-accent-fg",
  "no-violation": "border-border-strong bg-transparent text-fg-muted",
  "scoped-negative": "border-border-strong bg-surface-2 text-fg-muted",
  unknown: "border-dashed border-unknown/70 bg-unknown/5 text-unknown-fg",
};

function KindIcon({ d }: { d: VerdictDescription }) {
  switch (d.kind) {
    case "confirmed":
      return <ShieldCheck aria-hidden />;
    case "no-violation":
      return <Minus aria-hidden />;
    case "scoped-negative":
      return <CircleSlash aria-hidden />;
    default:
      if (d.detail?.includes("timeout")) return <Hourglass aria-hidden />;
      if (d.detail === "Not testable") return <ShieldQuestion aria-hidden />;
      return <CircleDashed aria-hidden />;
  }
}

export interface VerdictBadgeProps {
  verdict?: Verdict | string | null;
  execution_status?: ExecutionStatus | string | null;
  reason_code?: ReasonCode | string | null;
  testStatus?: string | null;
  size?: "sm" | "md" | "lg";
  /** Show the reason code (mono) after the label. */
  showReason?: boolean;
  /** Disable the explanation tooltip (e.g. inside another tooltip). */
  noTooltip?: boolean;
  className?: string;
}

export function VerdictBadge({
  verdict,
  execution_status,
  reason_code,
  testStatus,
  size = "md",
  showReason,
  noTooltip,
  className,
}: VerdictBadgeProps) {
  const d = describeVerdict({ verdict, execution_status, reason_code, testStatus });
  const badge = (
    <span
      role="status"
      aria-label={`Verdict: ${d.label}${d.detail ? ` (${d.detail})` : ""}. ${d.explanation}`}
      data-verdict-kind={d.kind}
      className={cn(
        "inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border font-semibold",
        size === "sm" && "px-1.5 py-0 text-xs leading-5 [&_svg]:size-3.5",
        size === "md" && "px-2 py-0.5 text-sm leading-5 [&_svg]:size-4",
        size === "lg" && "px-3 py-1.5 text-base [&_svg]:size-5",
        kindStyle[d.kind],
        className,
      )}
    >
      <KindIcon d={d} />
      {d.label}
      {showReason && reason_code ? (
        <span className="font-mono text-xs font-normal opacity-80">{reason_code}</span>
      ) : null}
    </span>
  );
  if (noTooltip) return badge;
  return (
    <SimpleTooltip
      content={
        <span className="flex flex-col gap-1">
          {d.detail ? <span className="font-semibold">{d.detail[0].toUpperCase() + d.detail.slice(1)}</span> : null}
          <span>{d.explanation}</span>
          <span className="font-mono text-xs opacity-80">{d.codes}</span>
        </span>
      }
    >
      <span tabIndex={0} className="inline-flex rounded-md">
        {badge}
      </span>
    </SimpleTooltip>
  );
}

/** Small legend explaining the verdict vocabulary. Put it near any table of outcomes. */
export function VerdictLegend({ className, compact }: { className?: string; compact?: boolean }) {
  const items: { node: React.ReactNode; text: string }[] = [
    {
      node: <VerdictBadge verdict="CONFIRMED" size="sm" noTooltip />,
      text: "Violation reproduced by the independent oracle and a fresh replay.",
    },
    {
      node: <VerdictBadge verdict="UNCONFIRMED" size="sm" noTooltip />,
      text: "Nothing established within the budget. Not a safety claim.",
    },
    {
      node: <VerdictBadge verdict="VERIFIED_NEGATIVE_SCOPE" size="sm" noTooltip />,
      text: "Reviewed negative, only within its stated scope.",
    },
    {
      node: <VerdictBadge execution_status="NOT_TESTED" size="sm" noTooltip />,
      text: "Untested, not testable, failed or timed out: unknown, never safe.",
    },
  ];
  return (
    <div
      className={cn("rounded-card border border-border bg-surface/60 px-4 py-3", className)}
      aria-label="Verdict legend"
    >
      <div className="mb-2 flex items-center gap-2 eyebrow">
        <Info className="h-3.5 w-3.5" aria-hidden />
        How to read outcomes
      </div>
      <ul className={cn("grid gap-x-6 gap-y-2", compact ? "grid-cols-1" : "grid-cols-1 xl:grid-cols-2")}>
        {items.map((it, i) => (
          <li key={i} className="flex items-center gap-3 text-sm text-fg-muted">
            <span className="shrink-0">{it.node}</span>
            <span>{it.text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
