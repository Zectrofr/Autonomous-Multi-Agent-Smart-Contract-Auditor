/**
 * Vertical stepper of the pipeline stages, driven by folded console events (live stream or replay).
 * Failed / timed-out stages are amber "unknown"; skipped stages are neutral with their note.
 * After a cancel (or once the run has ended) a stage that never reported has no outcome: unknown, never failed.
 * Expected stage times are an estimate from past console runs with the same model, shown only when n >= 2.
 */
import type * as React from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Check, CircleDashed, Hourglass, Loader2, SkipForward, TriangleAlert } from "lucide-react";
import { VerdictBadge } from "@/components/verdict";
import { StatusPill } from "@/components/StatusPill";
import { WrapId } from "@/components/WrapId";
import { formatInt, formatMs } from "@/lib/format";
import type { StageEstimates } from "@/lib/api";
import { STAGE_LABEL, STAGE_ORDER, type AttemptEvent, type FoldedEvents, type StageState } from "@/lib/run";
import { cn } from "@/lib/utils";

function StageIcon({ status }: { status: string | null }) {
  const base = "relative z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2";
  switch (status) {
    case "running":
      return (
        <span className={cn(base, "border-accent bg-accent/15 text-accent shadow-glow")}>
          <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden />
        </span>
      );
    case "ok":
      return (
        <span className={cn(base, "border-accent bg-accent text-accent-fg")}>
          <Check className="h-4 w-4" strokeWidth={3} aria-hidden />
        </span>
      );
    case "skipped":
      return (
        <span className={cn(base, "border-border-strong bg-surface-2 text-fg-muted")}>
          <SkipForward className="h-4 w-4" aria-hidden />
        </span>
      );
    case "failed":
      return (
        <span className={cn(base, "border-dashed border-unknown bg-unknown/10 text-unknown-fg")}>
          <TriangleAlert className="h-4 w-4" aria-hidden />
        </span>
      );
    case "timeout":
      return (
        <span className={cn(base, "border-dashed border-unknown bg-unknown/10 text-unknown-fg")}>
          <Hourglass className="h-4 w-4" aria-hidden />
        </span>
      );
    case null:
      return (
        <span className={cn(base, "border-border bg-surface text-fg-subtle")}>
          <CircleDashed className="h-4 w-4" aria-hidden />
        </span>
      );
    default:
      return (
        <span className={cn(base, "border-dashed border-unknown bg-unknown/10 text-unknown-fg")}>
          <CircleDashed className="h-4 w-4" aria-hidden />
        </span>
      );
  }
}

function detailChips(d: Record<string, unknown> | null): { k: string; v: string }[] {
  if (!d) return [];
  const out: { k: string; v: string }[] = [];
  for (const [k, raw] of Object.entries(d)) {
    if (k === "scanner_error") continue; // shown as its own line
    let v: string | null = null;
    if (typeof raw === "number") v = formatInt(raw);
    else if (typeof raw === "string") v = raw;
    else if (typeof raw === "boolean") v = raw ? "yes" : "no";
    else if (raw === null) v = "not available";
    else if (raw && typeof raw === "object" && typeof (raw as Record<string, unknown>).model_id === "string")
      v = String((raw as Record<string, unknown>).model_id);
    if (v === null) continue;
    out.push({ k: k.replace(/_/g, " "), v });
    if (out.length >= 4) break;
  }
  return out;
}

/** The scanner did not finish (e.g. the contract did not compile): recorded in the scan stage's detail. */
export function scannerFailed(s: StageState | undefined): boolean {
  const st = s?.detail?.scanner_status;
  return st === "failed" || st === "timeout";
}

function stagePill(s: StageState, upstreamFailed = false) {
  if (scannerFailed(s))
    return <StatusPill status="failed" label={s.detail?.scanner_status === "timeout" ? "Scanner timed out: unknown" : "Scanner failed: outcome unknown"} />;
  if (upstreamFailed && s.status === "skipped") return <StatusPill status="unknown" tone="unknown" label="Not run: outcome unknown" />;
  if (s.status === "failed") return <StatusPill status="failed" label="Failed: outcome unknown" />;
  if (s.status === "timeout") return <StatusPill status="timeout" label="Timed out: unknown" />;
  if (s.status === "cancelled") return <StatusPill status="cancelled" tone="unknown" label="Stopped: outcome unknown" />;
  if (s.status === "running") return <StatusPill status="running" />;
  if (s.status === "ok") return <StatusPill status="ok" />;
  if (s.status === "skipped") return <StatusPill status="skipped" />;
  return <StatusPill status={s.status} tone="unknown" />;
}

/** Why a stage without a status has no outcome once the run is over (null while the run is still going). */
type Unreported = null | "cancelled" | "ended";

function StageRow({
  name,
  s,
  elapsedMs,
  last,
  estimate,
  unreported,
  upstreamFailed,
}: {
  name: string;
  s: StageState | undefined;
  elapsedMs: number;
  last: boolean;
  estimate: { median_ms: number; n: number } | null;
  unreported: Unreported;
  /** An earlier stage failed or timed out (or the scanner did not finish): a skipped stage here is unknown. */
  upstreamFailed: boolean;
}) {
  const label = STAGE_LABEL[name] ?? { title: name, caption: "" };
  const status = s?.status ?? (unreported ? "unreported" : null);
  const running = status === "running";
  const showEstimate = !!estimate && estimate.n >= 2 && (status === null || running);
  const liveMs = running && s?.startedAt != null ? Math.max(0, elapsedMs - s.startedAt) : null;
  const chips = detailChips(s?.detail ?? null);
  return (
    <li
      className={cn("relative flex gap-4 pb-3", running && "before:absolute before:-inset-x-2 before:-top-1 before:bottom-1 before:rounded-md before:bg-accent/5")}
      aria-current={running ? "step" : undefined}
      data-stage={name}
      data-status={status ?? "waiting"}
    >
      {last ? null : (
        <span
          aria-hidden
          className={cn(
            "absolute left-[15px] top-8 h-[calc(100%-32px)] w-0.5",
            status === "ok" ? "bg-accent/50" : "bg-border",
          )}
        />
      )}
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={status ?? "pending"}
          initial={{ scale: 0.6, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          exit={{ scale: 0.6, opacity: 0 }}
          transition={{ duration: 0.18 }}
        >
          <StageIcon status={status} />
        </motion.span>
      </AnimatePresence>
      <div className={cn("relative flex min-w-0 flex-1 flex-col gap-1 pt-1", status === null && "[&_*]:!text-fg-subtle")}>
        <div className="flex min-w-0 items-center justify-between gap-3">
          <div className="flex min-w-0 items-baseline gap-2">
            <span className={cn("truncate text-base font-semibold", running ? "text-accent" : "text-fg")}>{label.title}</span>
            <span className="hidden truncate text-sm text-fg-subtle 2xl:inline">{label.caption}</span>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {running && liveMs !== null ? (
              <span className="tabular font-mono text-sm text-accent">{formatMs(liveMs)}</span>
            ) : s && typeof s.ms === "number" ? (
              <span className="tabular font-mono text-sm text-fg-muted">{formatMs(s.ms)}</span>
            ) : null}
            {s ? (
              stagePill(s, upstreamFailed)
            ) : unreported ? (
              <StatusPill
                status="unknown"
                tone="unknown"
                label={unreported === "cancelled" ? "Not run: outcome unknown" : "Not reported: unknown"}
              />
            ) : (
              <span className="text-xs text-fg-subtle">waiting</span>
            )}
          </div>
        </div>
        {scannerFailed(s) && typeof s?.detail?.scanner_error === "string" ? (
          <p className="text-sm text-unknown-fg" data-testid="scanner-error">
            {String(s.detail.scanner_error).slice(0, 400)}
          </p>
        ) : null}
        {s?.note || s?.error ? (
          <p
            className={cn(
              "text-sm",
              s.error || status === "failed" || status === "timeout" || (upstreamFailed && status === "skipped") ? "text-unknown-fg" : "text-fg-muted",
            )}
          >
            {upstreamFailed && status === "skipped" && !s.error ? `${s.note ?? "not run"}: an earlier stage did not finish, so this is unknown` : (s.error ?? s.note)}
          </p>
        ) : null}
        {showEstimate ? (
          <p className="text-xs text-fg-subtle" data-testid="stage-estimate">
            expected about <span className="tabular font-mono text-fg-muted">{formatMs(estimate!.median_ms)}</span>
            {" "}· estimate from {formatInt(estimate!.n)} past runs
            {running && elapsedMs - (s?.startedAt ?? elapsedMs) > estimate!.median_ms ? " · taking longer than usual" : ""}
          </p>
        ) : null}
        {chips.length ? (
          <div className="flex flex-wrap gap-1.5">
            {chips.map((c) => (
              <span
                key={c.k}
                className="inline-flex max-w-full items-baseline gap-1 rounded-sm border border-border bg-surface-2 px-1.5 text-xs text-fg-muted"
                title={`${c.k}: ${c.v}`}
              >
                <span className="shrink-0 text-fg-subtle">{c.k}</span>
                <WrapId value={String(c.v)} coarse className="min-w-0 text-fg" />
              </span>
            ))}
          </div>
        ) : null}
      </div>
    </li>
  );
}

export function StageTimeline({
  folded,
  elapsedMs,
  estimates,
}: {
  folded: FoldedEvents;
  elapsedMs: number;
  /** GET /api/stage-estimates for the run's model; per-stage values with n < 2 are not shown. */
  estimates?: StageEstimates | null;
}) {
  const map = new Map(folded.stages.map((s) => [s.stage, s]));
  const unreported: Unreported = folded.cancelled ? "cancelled" : folded.done ? "ended" : null;
  const names: string[] = [...STAGE_ORDER, ...folded.stages.map((s) => s.stage).filter((n) => !(STAGE_ORDER as readonly string[]).includes(n))];
  const firstFail = names.findIndex((n) => {
    const s = map.get(n);
    return !!s && (s.status === "failed" || s.status === "timeout" || scannerFailed(s));
  });
  return (
    <ol className="flex flex-col" aria-label="Pipeline stages">
      {names.map((n, i) => (
        <StageRow
          key={n}
          name={n}
          s={map.get(n)}
          elapsedMs={elapsedMs}
          last={i === names.length - 1}
          estimate={estimates?.stages?.[n] ?? null}
          unreported={unreported}
          upstreamFailed={firstFail >= 0 && i > firstFail}
        />
      ))}
    </ol>
  );
}

export function AttemptList({ attempts }: { attempts: AttemptEvent[] }) {
  if (!attempts.length)
    return <p className="measure text-base text-fg-muted">No attempt has reported yet. Attempts appear here as the verifier writes them.</p>;
  return (
    <ul className="flex flex-col gap-2">
      <AnimatePresence initial={false}>
        {attempts.map((a) => (
          <motion.li
            key={a.attempt_id ?? `${a.job_id}-${a.try}`}
            layout
            initial={{ opacity: 0, x: -8 }}
            animate={{ opacity: 1, x: 0 }}
            className="flex min-w-0 flex-col gap-1.5 rounded-md border border-border bg-surface-2/60 px-3 py-2"
          >
            <span className="flex min-w-0 items-center gap-3">
              <span className="shrink-0 rounded-sm bg-surface-3 px-1.5 text-xs font-semibold text-fg-muted">
                try {a.try ?? "?"}
              </span>
              <span className="min-w-0 flex-1 truncate font-mono text-sm text-fg" title={a.attempt_id ?? undefined}>
                {a.attempt_id ?? "attempt id not recorded"}
              </span>
            </span>
            <span className="flex items-center justify-between gap-3">
              <VerdictBadge verdict={a.verdict} execution_status={a.execution_status} reason_code={a.reason_code} size="sm" />
              {a.offset !== null ? <span className="tabular shrink-0 font-mono text-xs text-fg-subtle">at +{formatMs(a.offset)}</span> : null}
            </span>
          </motion.li>
        ))}
      </AnimatePresence>
    </ul>
  );
}

/** Elapsed clock display. */
export function ElapsedClock({ ms, label = "elapsed" }: { ms: number; label?: string }): React.ReactElement {
  return (
    <span className="inline-flex items-baseline gap-1.5">
      <span className="eyebrow">{label}</span>
      <span className="tabular font-mono text-lg font-semibold text-fg">{formatMs(ms)}</span>
    </span>
  );
}
