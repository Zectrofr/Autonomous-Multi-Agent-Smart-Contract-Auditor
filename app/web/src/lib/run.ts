/**
 * Adapters for run-related API responses used by the Overview and Audit pages.
 * The API wraps some payloads (e.g. `{report, stages}`, `{attempts}`); these helpers
 * accept either shape so the pages never break on a wrapper change.
 */
import type {
  Attempt,
  AvailableModel,
  AvailableModels,
  ConsoleEvent,
  RunRegistry,
  RunReport,
  RunRow,
  RunSource,
  RunStage,
} from "./api";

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

export interface RunDetail {
  run_id: string;
  report: RunReport | null;
  stages: (RunStage & { offset_ms?: number | null; detail?: AnyRecord | null })[];
  sources?: unknown[];
  missing?: string[];
}

/** Normalise GET /api/runs/{id}: `{run_id, report, stages}` or a bare report. */
export function runDetailOf(data: unknown): RunDetail | null {
  if (!data || typeof data !== "object") return null;
  const d = data as AnyRecord;
  if ("report" in d) {
    return {
      run_id: String(d.run_id ?? (d.report as AnyRecord | null)?.run_id ?? ""),
      report: (d.report as RunReport | null) ?? null,
      stages: Array.isArray(d.stages) ? (d.stages as RunDetail["stages"]) : [],
      sources: d.sources as unknown[] | undefined,
      missing: d.missing as string[] | undefined,
    };
  }
  const r = d as unknown as RunReport;
  return { run_id: r.run_id, report: r, stages: Array.isArray(r.stages) ? (r.stages as RunDetail["stages"]) : [], sources: r.sources, missing: r.missing };
}

/** Normalise GET /api/runs/{id}/attempts: `{attempts:[...]}` or a list. */
export function attemptsOf(data: unknown): (Attempt & AnyRecord)[] {
  if (Array.isArray(data)) return data as (Attempt & AnyRecord)[];
  if (data && typeof data === "object" && Array.isArray((data as AnyRecord).attempts))
    return (data as { attempts: (Attempt & AnyRecord)[] }).attempts;
  return [];
}

/** Registry records from GET /api/runs/{id}/registry. */
export function registryRecordsOf(data: RunRegistry | undefined | null) {
  return Array.isArray(data?.records) ? data!.records! : [];
}

/** Line range per finding from GET /api/runs/{id}/source (list with `lines` / start/end, or a map). */
export function findingLines(src: RunSource | undefined | null): Map<string, { start: number; end: number }> {
  const out = new Map<string, { start: number; end: number }>();
  const f = src?.findings as unknown;
  if (Array.isArray(f)) {
    for (const e of f as AnyRecord[]) {
      const id = typeof e.finding_id === "string" ? e.finding_id : null;
      if (!id) continue;
      const lines = e.lines as unknown;
      if (Array.isArray(lines) && typeof lines[0] === "number") {
        out.set(id, { start: lines[0] as number, end: (typeof lines[1] === "number" ? lines[1] : lines[0]) as number });
      } else if (typeof e.start === "number") {
        out.set(id, { start: e.start as number, end: typeof e.end === "number" ? (e.end as number) : (e.start as number) });
      }
    }
  } else if (f && typeof f === "object") {
    for (const [id, v] of Object.entries(f as Record<string, { start?: number; end?: number }>)) {
      if (typeof v?.start === "number") out.set(id, { start: v.start, end: v.end ?? v.start });
    }
  }
  return out;
}

export interface ModelChoice {
  provider: string;
  model: string;
  isDefault: boolean;
  seen: boolean;
}

/**
 * Provider / model choices from GET /api/models/available. Accepts the backend shape
 * `{providers, default_provider, default_models, models_seen_in_runs}` and the flat list shape.
 */
export function modelChoicesOf(data: AvailableModels | AvailableModel[] | undefined): {
  providers: string[];
  defaultProvider: string | null;
  choices: ModelChoice[];
  topKDefault: number | null;
} {
  if (!data) return { providers: [], defaultProvider: null, choices: [], topKDefault: null };
  if (Array.isArray(data)) {
    const providers = Array.from(new Set(data.map((m) => m.provider)));
    return {
      providers,
      defaultProvider: data.find((m) => m.default)?.provider ?? providers[0] ?? null,
      choices: data.map((m) => ({ provider: m.provider, model: m.model, isDefault: !!m.default, seen: false })),
      topKDefault: null,
    };
  }
  const d = data as AnyRecord;
  const providers = Array.isArray(d.providers) ? (d.providers as string[]) : [];
  const defaults = (d.default_models as Record<string, string> | undefined) ?? {};
  const seen = (d.models_seen_in_runs as Record<string, string[]> | undefined) ?? {};
  const choices: ModelChoice[] = [];
  const push = (provider: string, model: string, isDefault: boolean, wasSeen: boolean) => {
    const ex = choices.find((c) => c.provider === provider && c.model === model);
    if (ex) {
      ex.isDefault ||= isDefault;
      ex.seen ||= wasSeen;
    } else choices.push({ provider, model, isDefault, seen: wasSeen });
  };
  for (const [p, m] of Object.entries(defaults)) if (m) push(p, m, true, false);
  for (const [p, ms] of Object.entries(seen)) for (const m of ms ?? []) push(p, m, false, true);
  if (Array.isArray(d.models)) for (const m of d.models as AvailableModel[]) push(m.provider, m.model, !!m.default, false);
  const allProviders = Array.from(new Set([...providers, ...choices.map((c) => c.provider)]));
  return {
    providers: allProviders,
    defaultProvider: typeof d.default_provider === "string" ? d.default_provider : allProviders[0] ?? null,
    choices,
    topKDefault: typeof d.top_k_default === "number" ? d.top_k_default : null,
  };
}

/* ------------------------------------------------------------------ */
/* Events                                                              */
/* ------------------------------------------------------------------ */

type Ev = ConsoleEvent & AnyRecord;

/** Offset of an event in ms from run start: `offset_ms`, else derived from ISO / numeric `t`. */
export function eventOffset(e: Ev, firstT?: number | null): number | null {
  if (typeof e.offset_ms === "number") return e.offset_ms;
  const t = typeof e.t === "string" ? Date.parse(e.t) : typeof e.t === "number" ? (e.t > 1e11 ? e.t : e.t * 1000) : NaN;
  if (!Number.isFinite(t) || firstT == null) return null;
  return t - firstT;
}

export function eventTime(e: Ev): number | null {
  const t = typeof e.t === "string" ? Date.parse(e.t) : typeof e.t === "number" ? (e.t > 1e11 ? e.t : e.t * 1000) : NaN;
  return Number.isFinite(t) ? t : null;
}

/** For the replay player: put the offset (ms) into `t`, so timing uses `offset_ms` exactly. */
export function eventsForPlayer(events: ConsoleEvent[] | undefined): ConsoleEvent[] | undefined {
  if (!events) return undefined;
  const ts = events.map((e) => eventTime(e as Ev));
  const first = ts.find((t) => t !== null) ?? null;
  let last = 0;
  return events.map((e) => {
    const o = eventOffset(e as Ev, first);
    if (o !== null) last = Math.max(last, o);
    return { ...e, t: o ?? last } as ConsoleEvent;
  });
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
  done: { exit_code: number | null; offset: number | null } | null;
  errors: string[];
}

/** Fold the event list (live or replay) into per-stage state, attempts, done and errors. */
export function foldEvents(events: ConsoleEvent[]): FoldedEvents {
  const byStage = new Map<string, StageState>();
  const attempts = new Map<string, AttemptEvent>();
  let done: FoldedEvents["done"] = null;
  const errors: string[] = [];
  const first = events.map((e) => eventTime(e as Ev)).find((t) => t !== null) ?? null;
  for (const raw of events) {
    const e = raw as Ev;
    const off = eventOffset(e, first);
    if (e.type === "stage") {
      const prev = byStage.get(e.stage);
      const isUpdate = e.update === true;
      const next: StageState = {
        stage: e.stage,
        status: isUpdate && prev ? prev.status : String(e.status),
        ms: typeof e.ms === "number" ? e.ms : prev?.ms ?? null,
        note: (e.note as string | null | undefined) ?? prev?.note ?? null,
        error: (e.error as string | null | undefined) ?? prev?.error ?? null,
        detail: (e.detail as AnyRecord | null | undefined) ?? prev?.detail ?? null,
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
        // Only a recorded offset is shown: live attempt events carry the stream time, not the file time.
        offset: typeof e.offset_ms === "number" ? e.offset_ms : null,
      });
    } else if (e.type === "done") {
      done = { exit_code: e.exit_code ?? null, offset: off };
    } else if (e.type === "error") {
      errors.push(e.message);
    }
  }
  const known = STAGE_ORDER.filter((s) => byStage.has(s)).map((s) => byStage.get(s)!);
  const extra = Array.from(byStage.values()).filter((s) => !(STAGE_ORDER as readonly string[]).includes(s.stage));
  return { stages: [...known, ...extra], attempts: Array.from(attempts.values()), done, errors };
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
