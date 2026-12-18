/**
 * Helpers for the run endpoints and the event stream, used by the Overview, Audit and Run pages.
 */
import type {
  Attempt,
  AttemptsResponse,
  AvailableModels,
  ConsoleEvent,
  RunDetailResponse,
  RunRegistry,
  RunRow,
  RunSource,
} from "./api";
import { verdictCodes, verdictCountLabel, verdictLabel } from "./verdicts";

/** Pipeline stages in their execution order (pipeline.run). */
export const STAGE_ORDER = [
  "source",
  "scan",
  "features",
  "rank",
  "select",
  "warmup",
  "agent",
  "evidence",
  "export",
  "report",
] as const;

export const STAGE_LABEL: Record<string, { title: string; caption: string }> = {
  source: { title: "Source", caption: "Read the contract and pin the compiler" },
  scan: { title: "Scan", caption: "Static analysis findings" },
  features: { title: "Features", caption: "Per-finding ranking features" },
  rank: { title: "Rank", caption: "Order findings by model score" },
  select: { title: "Select", caption: "Pick the top-k findings within the budget" },
  warmup: { title: "Warm-up", caption: "Load the generation model" },
  agent: { title: "Check sequences", caption: "Generate and verify, two fresh replays" },
  evidence: { title: "Evidence", caption: "Commit manifests to the registry and verify" },
  export: { title: "Export", caption: "Write attempt records" },
  report: { title: "Report", caption: "Write report.json and report.md" },
};

export type AnyRecord = Record<string, unknown>;

export type RunDetail = RunDetailResponse;

/** GET /api/runs/{id} as is (null while loading). */
export function runDetailOf(data: RunDetailResponse | undefined): RunDetail | null {
  return data ?? null;
}

/** Attempts of GET /api/runs/{id}/attempts. */
export function attemptsOf(data: AttemptsResponse | undefined): Attempt[] {
  return data?.attempts ?? [];
}

/** Registry records from GET /api/runs/{id}/registry. */
export function registryRecordsOf(data: RunRegistry | undefined | null) {
  return data?.records ?? [];
}

/** Line range per finding from GET /api/runs/{id}/source. */
export function findingLines(src: RunSource | undefined | null): Map<string, { start: number; end: number }> {
  const out = new Map<string, { start: number; end: number }>();
  for (const f of src?.findings ?? []) {
    if (f.finding_id && f.lines) out.set(f.finding_id, { start: f.lines[0], end: f.lines[1] });
  }
  return out;
}

export interface ModelChoice {
  provider: string;
  model: string;
  isDefault: boolean;
  seen: boolean;
}

/** Provider / model choices from GET /api/models/available (pipeline defaults plus models seen in runs). */
export function modelChoicesOf(data: AvailableModels | undefined): {
  providers: string[];
  defaultProvider: string | null;
  choices: ModelChoice[];
  topKDefault: number | null;
} {
  if (!data) return { providers: [], defaultProvider: null, choices: [], topKDefault: null };
  const choices: ModelChoice[] = [];
  const push = (provider: string, model: string, isDefault: boolean, wasSeen: boolean) => {
    const ex = choices.find((c) => c.provider === provider && c.model === model);
    if (ex) {
      ex.isDefault ||= isDefault;
      ex.seen ||= wasSeen;
    } else choices.push({ provider, model, isDefault, seen: wasSeen });
  };
  for (const [p, m] of Object.entries(data.default_models ?? {})) if (m) push(p, m, true, false);
  for (const [p, ms] of Object.entries(data.models_seen_in_runs ?? {})) for (const m of ms ?? []) push(p, m, false, true);
  const providers = Array.from(new Set([...(data.providers ?? []), ...choices.map((c) => c.provider)]));
  return {
    providers,
    defaultProvider: data.default_provider ?? providers[0] ?? null,
    choices,
    topKDefault: data.top_k_default,
  };
}

/* ------------------------------------------------------------------ */
/* Events                                                              */
/* ------------------------------------------------------------------ */

/** UTC time of an event (ms since epoch), from its ISO `t`. */
export function eventTime(e: ConsoleEvent): number | null {
  const t = Date.parse(e.t);
  return Number.isFinite(t) ? t : null;
}

/** Offset of an event in ms from run start: `offset_ms`, else derived from `t` and the first event time. */
export function eventOffset(e: ConsoleEvent, firstT?: number | null): number | null {
  if (typeof e.offset_ms === "number") return e.offset_ms;
  const t = eventTime(e);
  return t === null || firstT == null ? null : t - firstT;
}

export interface StageState {
  stage: string;
  status: string;
  ms: number | null;
  note: string | null;
  error: string | null;
  detail: AnyRecord | null;
  /** Offset (ms) at which the stage started running, when known. */
  startedAt: number | null;
}

export interface AttemptEvent {
  job_id: string | null;
  attempt_id: string | null;
  try: number | null;
  verdict: string | null;
  execution_status: string | null;
  reason_code: string | null;
  offset: number | null;
}

export interface FoldedEvents {
  stages: StageState[];
  attempts: AttemptEvent[];
  done: { exit_code: number | null; offset: number | null; cancelled?: boolean } | null;
  errors: string[];
  /** Set when the run was cancelled from the console: stages that had not finished have no outcome. */
  cancelled: { message: string; unfinished: string[]; interrupted?: boolean } | null;
}

/** Fold the event list (live or replay) into per-stage state, attempts, done and errors. */
export function foldEvents(events: ConsoleEvent[]): FoldedEvents {
  const byStage = new Map<string, StageState>();
  const attempts = new Map<string, AttemptEvent>();
  let done: FoldedEvents["done"] = null;
  const errors: string[] = [];
  let cancelled: FoldedEvents["cancelled"] = null;
  const first = events.map(eventTime).find((t) => t !== null) ?? null;
  for (const e of events) {
    const off = eventOffset(e, first);
    if (e.type === "stage") {
      const prev = byStage.get(e.stage);
      const isUpdate = e.update === true;
      const next: StageState = {
        stage: e.stage,
        status: isUpdate && prev ? prev.status : String(e.status),
        ms: typeof e.ms === "number" ? e.ms : prev?.ms ?? null,
        note: e.note ?? prev?.note ?? null,
        error: e.error ?? prev?.error ?? null,
        detail: e.detail ?? prev?.detail ?? null,
        startedAt: e.status === "running" ? off : prev?.startedAt ?? (off !== null && typeof e.ms === "number" ? off - e.ms : null),
      };
      byStage.set(e.stage, next);
    } else if (e.type === "attempt") {
      const key = e.attempt_id ?? `${e.job_id}#${e.try}`;
      attempts.set(key, {
        job_id: e.job_id ?? null,
        attempt_id: e.attempt_id ?? null,
        try: e.try ?? null,
        verdict: e.verdict ?? null,
        execution_status: e.execution_status ?? null,
        reason_code: e.reason_code ?? null,
        // Live and replayed attempts carry offset_ms from the attempt_result.json file time.
        offset: typeof e.offset_ms === "number" ? e.offset_ms : null,
      });
    } else if (e.type === "done") {
      done = { exit_code: e.exit_code ?? null, offset: off, cancelled: e.cancelled === true };
    } else if (e.type === "cancelled" || e.type === "interrupted") {
      cancelled = { message: e.message, unfinished: e.unfinished ?? [], interrupted: e.type === "interrupted" };
      // a stage that was running when the run was stopped has no outcome: unknown, not failed
      for (const [k, st] of byStage) if (st.status === "running") byStage.set(k, { ...st, status: "cancelled" });
    } else if (e.type === "error") {
      errors.push(e.message);
    }
  }
  const known = STAGE_ORDER.filter((s) => byStage.has(s)).map((s) => byStage.get(s)!);
  const extra = Array.from(byStage.values()).filter((s) => !(STAGE_ORDER as readonly string[]).includes(s.stage));
  return { stages: [...known, ...extra], attempts: Array.from(attempts.values()), done, errors, cancelled };
}

/** What the scan stage recorded: "failed" / "timeout" (scanner did not finish: findings unknown), "none" (scanner
 * finished with zero findings), "findings", or null when the stage is not in the report. */
export function scanOutcome(
  stages: ReadonlyArray<{ stage: string; status?: string | null; [k: string]: unknown }> | null | undefined,
): { kind: "failed" | "timeout" | "none" | "findings"; error: string | null } | null {
  const s = stages?.find((x) => x.stage === "scan");
  if (!s) return null;
  const st = typeof s.scanner_status === "string" ? s.scanner_status : null;
  const err = typeof s.scanner_error === "string" ? s.scanner_error : typeof s.error === "string" ? s.error : null;
  if (s.status === "failed" || st === "failed") return { kind: "failed", error: err };
  if (s.status === "timeout" || st === "timeout") return { kind: "timeout", error: err };
  if (s.status === "skipped") return { kind: "failed", error: typeof s.note === "string" ? s.note : null };
  return { kind: typeof s.findings === "number" && s.findings === 0 ? "none" : "findings", error: null };
}

/* ------------------------------------------------------------------ */
/* Outcome headline                                                    */
/* ------------------------------------------------------------------ */

export type Headline =
  | { kind: "confirmed"; count: number; tested: number; total: number }
  | { kind: "no-violation"; count: number; tested: number; total: number }
  | { kind: "unknown"; tested: number; total: number };

/**
 * Overall outcome of a run:
 *  any CONFIRMED row         -> confirmed (count)
 *  else any UNCONFIRMED row  -> no violation established within the budget (not a safety claim)
 *  else                      -> not testable / not tested: unknown
 * Ranked-but-untested rows never count as negative.
 */
export function runHeadline(rows: RunRow[]): Headline {
  const total = rows.length;
  const tested = rows.filter((r) => !!r.outcome?.verdict).length;
  const confirmed = rows.filter((r) => r.outcome?.verdict === "CONFIRMED").length;
  if (confirmed > 0) return { kind: "confirmed", count: confirmed, tested, total };
  const unconfirmed = rows.filter((r) => r.outcome?.verdict === "UNCONFIRMED").length;
  if (unconfirmed > 0) return { kind: "no-violation", count: unconfirmed, tested, total };
  return { kind: "unknown", tested, total };
}

/** Coarse group of a row's test status for filtering: text before ":" ("tested", "not testable", ...). */
export function testStatusGroup(s: string | null | undefined): string {
  if (!s) return "unknown";
  return s.split(":")[0].trim() || "unknown";
}

/** Newest run with a CONFIRMED row (the default recorded run to replay); else the newest run. */
export function newestConfirmedRun<T extends { verdict_counts?: Record<string, number> | null; has_report?: boolean }>(
  runs: T[] | undefined,
): T | undefined {
  return runs?.find((r) => (r.verdict_counts?.CONFIRMED ?? 0) > 0) ?? runs?.[0];
}

/** Default replay: the newest console run (not a stub run) with a CONFIRMED row, read from /api/runs (newest
 * first); falls back to the newest confirmed run of any kind, then the newest run. */
export function defaultReplayRun<
  T extends { verdict_counts?: Record<string, number> | null; has_report?: boolean; console?: boolean | null; stub?: boolean | null },
>(runs: T[] | undefined): T | undefined {
  const withReport = runs?.filter((r) => r.has_report);
  return (
    withReport?.find((r) => r.console === true && r.stub !== true && (r.verdict_counts?.CONFIRMED ?? 0) > 0) ??
    newestConfirmedRun(withReport)
  );
}

/* ------------------------------------------------------------------ */
/* Reference re-run line (Audit demo cards)                           */
/* ------------------------------------------------------------------ */

export interface RerunParts {
  /** "patched: No violation established (3 of 3 targets)"; null when not in the re-run / not available. */
  outcome: string | null;
  /** Re-run id, e.g. "auto-val-20261211b". */
  runId: string | null;
  /** Raw codes for a tooltip, e.g. "UNCONFIRMED 3". */
  codes: string | null;
  /** The whole sentence (accessible name, selected-contract card). */
  full: string;
}

/**
 * The demo-card line for a fixture from the newest reference re-run, e.g.
 * "Reference re-run auto-val-20261211b: patched: No violation established (3 of 3 targets)".
 * Reads `reference_rerun` of GET /api/demo-contracts (same file as the Verification page); verdict words come from
 * the one label mapping (lib/verdicts). Returns null for contracts that are not case fixtures.
 */
export function rerunParts(d: {
  side?: string | null;
  case_id?: string | null;
  reference_rerun?: { run_id: string | null; in_rerun: boolean; targets: number; counts: Record<string, number> } | null;
}): RerunParts | null {
  if (!d.case_id) return null;
  const rr = d.reference_rerun;
  if (rr === undefined || rr === null) return { outcome: null, runId: null, codes: null, full: "Reference re-run: not available" };
  if (!rr.in_rerun) return { outcome: null, runId: rr.run_id, codes: null, full: "Not in latest re-run" };
  const parts = Object.entries(rr.counts).sort((a, b) => b[1] - a[1]);
  const side = d.side ? `${d.side}: ` : "";
  const body =
    parts.length === 1
      ? `${verdictCountLabel(parts[0][0])} (${parts[0][1]} of ${rr.targets} targets)`
      : `${parts.map(([k, n]) => `${verdictCountLabel(k)} ${n}`).join(", ")} (${rr.targets} targets)`;
  const outcome = `${side}${body}`;
  const runId = rr.run_id ?? "(id not recorded)";
  return {
    outcome,
    runId,
    codes: parts.map(([k, n]) => `${k === "no_verdict" ? "no verdict" : k} ${n}`).join(", "),
    full: `Reference re-run ${runId}: ${outcome}`,
  };
}

/** The whole demo-card sentence (see rerunParts). */
export function rerunLine(d: Parameters<typeof rerunParts>[0]): string | null {
  return rerunParts(d)?.full ?? null;
}

/** Short note for the earlier case manifest outcome (before review). */
export function earlierRunNote(d: {
  earlier_run?: { run_id: string; verdict: string | null; execution_status: string | null; reason_code: string | null } | null;
  side?: string | null;
}): string | null {
  const e = d.earlier_run;
  if (!e) return null;
  const what =
    e.verdict || e.execution_status || e.reason_code
      ? `${verdictLabel(e.verdict)} (${verdictCodes(e)})`
      : "not recorded";
  return `Earlier run ${e.run_id} (before review), ${d.side ?? ""} fixture: ${what}`.replace(/\s+/g, " ");
}
