/**
 * Typed client for the AMASCA Console API (app.api, served at /api).
 *
 * Conventions shared by every endpoint:
 *  - each response object carries `sources: string[]` (files read) and may carry
 *    `missing: string[]` (files that were absent). Absent values arrive as null and
 *    must be shown as "not available", never as zero / negative / safe.
 *  - types below are deliberately tolerant (`| null`, optional fields, index
 *    signatures) because they mirror files written by the pipeline.
 */
import { useMutation, useQuery, useQueryClient, type UseQueryOptions } from "@tanstack/react-query";

export { useEventStream, useReplayPlayer } from "./stream";
export type { EventStreamState, ReplayPlayer, ReplaySpeed } from "./stream";

/* ------------------------------------------------------------------ */
/* Shared                                                              */
/* ------------------------------------------------------------------ */

export interface Sourced {
  sources?: unknown[];
  missing?: string[];
}

export type Verdict = "CONFIRMED" | "UNCONFIRMED" | "VERIFIED_NEGATIVE_SCOPE";

export type ExecutionStatus =
  | "NOT_TESTED"
  | "COMPLETED"
  | "TIMEOUT"
  | "BUILD_ERROR"
  | "INFRA_ERROR"
  | "UNSUPPORTED"
  | "REJECTED";

export type ReasonCode =
  | "PROPERTY_VIOLATION_REPLAYED"
  | "SCOPED_NEGATIVE_REVIEWED"
  | "NO_VIOLATION_ESTABLISHED"
  | "EVIDENCE_INCOMPLETE"
  | "EVIDENCE_CONTRADICTION"
  | "NOT_SCHEDULED"
  | "TIME_BUDGET_EXCEEDED"
  | "COMPILATION_FAILED"
  | "ENVIRONMENT_FAILURE"
  | "UNSUPPORTED_TARGET"
  | "POLICY_REJECTED";

export type LabelValue = "POSITIVE" | "NEGATIVE_SCOPE" | "UNLABELED";

/** Interval as returned by the API: [lo, hi]. */
export type CI95 = [number, number];

export interface MeanCI {
  mean: number | null;
  ci95: CI95 | null;
  n_seeds?: number | null;
}

/* ------------------------------------------------------------------ */
/* Endpoint types                                                      */
/* ------------------------------------------------------------------ */

export interface Health extends Sourced {
  ok: boolean;
  version: string | null;
  repo_head: string | null;
  repo_ref?: string | null;
  artifacts_root?: string | null;
}

export interface PromotedSummary {
  model_id: string | null;
  curated_pr_auc: MeanCI | null;
  [k: string]: unknown;
}

export interface OverviewKpis {
  inventory: number | null;
  scan_set: number | null;
  scanned: number | null;
  findings: number | null;
  validated_cases: number | null;
  /** Validated cases whose automated criteria still hold now (same computation as /api/verification kpis). */
  qualifies_now?: number | null;
  cases_total: number | null;
  verifier_positives: number | null;
  latest_snapshot: string | null;
  promoted: { C1?: PromotedSummary | null; C2?: PromotedSummary | null } | null;
  [k: string]: unknown;
}

export interface Overview extends Sourced {
  kpis: OverviewKpis;
  case_status_counts?: Record<string, number>;
  recent_runs: RunSummary[];
  /** Newest run with a report that was not started with the stub pipeline (null: none). */
  latest_run?: {
    run_id: string;
    written_at: string | null;
    findings: number | null;
    attempts: number | null;
    tries: number | null;
    verdicts: Record<string, number>;
    registry: { ok: boolean | null; records: number | null; checked_at: string | null; source: string };
  } | null;
}

/** One entry of corpus provenance.json (GET /api/dataset `sources_list`). */
export interface ProvenanceSource {
  name: string;
  repo?: string | null;
  revision?: string | null;
  url?: string | null;
  licence?: string | null;
  download_date?: string | null;
  status?: string | null;
  reason?: string | null;
  count: number | null;
  raw_files_read?: number | null;
  unique_raw?: number | null;
  [k: string]: unknown;
}

export interface DatasetFunnel {
  raw_unique?: number | null;
  inventory: number | null;
  scan_set: number | null;
  compiled: number | null;
  scanned: number | null;
  findings: number | null;
  [k: string]: number | null | undefined;
}

export interface Dataset extends Sourced {
  funnel: DatasetFunnel;
  by_split: Record<string, unknown>;
  by_solc: Record<string, unknown>;
  statuses: Record<string, number | null>;
  index_stats?: Record<string, unknown> | null;
  /** Corpus provenance entries (provenance.json). `sources` lists the files read, as on every endpoint. */
  sources_list: ProvenanceSource[];
  provenance_schema?: unknown;
  [k: string]: unknown;
}

/** File paths read for a response (string entries of `sources`). */
export function sourcePaths(r: { sources?: unknown } | undefined | null): string[] {
  if (!r || !Array.isArray(r.sources)) return [];
  return Array.from(new Set(r.sources.filter((s): s is string => typeof s === "string")));
}

/** Provenance entries of the dataset endpoint. */
export function provenanceSources(d: Dataset | undefined | null): ProvenanceSource[] {
  return Array.isArray(d?.sources_list) ? d!.sources_list : [];
}

export interface RegistryEntry {
  seq: number;
  kind: "C1" | "C2" | string;
  model_id: string;
  method?: string | null;
  created?: string | null;
  /** PR-AUC per pool (validation, test, curated_test, ...). */
  pr_auc?: Record<string, MeanCI | null> | null;
  promoted?: boolean;
  current?: boolean;
  decision?: { rule_id?: string | null; reason?: string | null } | null;
  label_snapshot?: { version?: string | null; [k: string]: unknown } | null;
  entry_sha256?: string | null;
  [k: string]: unknown;
}

export type ComparisonArm = "C1 XGBoost" | "C2 GNN" | "severity baseline" | "random baseline" | string;
export type ComparisonPool = "curated_test" | "test" | "validation" | string;

export interface ComparisonRow {
  arm: ComparisonArm;
  model_id?: string | null;
  pool: ComparisonPool;
  mean: number | null;
  ci95: CI95 | null;
  n_seeds: number | null;
  [k: string]: unknown;
}

export interface Models extends Sourced {
  entries: RegistryEntry[];
  promoted: { C1?: RegistryEntry | null; C2?: RegistryEntry | null };
  comparison: ComparisonRow[];
  rules: Record<string, unknown>;
  note?: string | null;
}

export interface CaseSide {
  verdict: Verdict | null;
  execution_status?: ExecutionStatus | null;
  reason_code?: ReasonCode | null;
  [k: string]: unknown;
}

export interface RerunTarget {
  target: string | null;
  verdict: Verdict | null;
  execution_status?: ExecutionStatus | null;
  reason_code?: ReasonCode | null;
  attempt_id?: string | null;
}

export interface VerificationCase {
  case_id: string;
  class: string | null;
  review_status: string | null;
  reviewer: string | null;
  faulty: CaseSide | null;
  patched: CaseSide | null;
  auto_validation: {
    qualifies: boolean | null;
    failed?: string[] | boolean | null;
    /** Copied reason per failed criterion (stale recipe hash, no job in the seed runs). */
    failed_detail?: Record<string, string | null> | null;
    policy?: string | null;
    checked_at?: string | null;
    seed_runs?: string[] | null;
    [k: string]: unknown;
  } | null;
  /** Attempts of this case in the newest reference re-run, per side (null: case not in that re-run). */
  rerun?: Partial<Record<"faulty" | "patched", RerunTarget[]>> | null;
  review_note?: string | null;
  review_checked?: string[] | null;
  variants: { total: number | null; pinned: number | null } | null;
  [k: string]: unknown;
}

export interface LabelSnapshot {
  version: string;
  built_at: string | null;
  by_label_value: Partial<Record<LabelValue, number>> & Record<string, number>;
  by_split: Record<string, number>;
  current: boolean;
  latest: boolean;
  [k: string]: unknown;
}

export interface Verification extends Sourced {
  cases: VerificationCase[];
  status_counts: Record<string, number>;
  /** Case figures computed once by the API (the Overview reads the same values); null = not available. */
  kpis?: {
    validated_cases: number | null;
    cases_total: number | null;
    qualifies_now: number | null;
    variants_total: number | null;
    variants_pinned: number | null;
  };
  /** The case manifest run that recorded the per-side reference trigger outcomes (before review). */
  case_manifest: { run_id: string | null; written_at: string | null; path: string } | null;
  /** The newest reference-trigger re-run (artifacts/auto-val-*), primary outcome source. */
  reference_rerun?: {
    run_id: string | null;
    policy: string | null;
    path: string;
    written_at: string | null;
    totals: Record<string, Record<string, number>>;
  } | null;
  snapshots: LabelSnapshot[];
  generated: {
    selection: Record<string, unknown> | null;
    batch: { status_counts: Record<string, number>; entries: Record<string, unknown>[] } | null;
  } | null;
}

export interface RunSummary {
  run_id: string;
  written_at: string | null;
  contract_path: string | null;
  contract_sha256: string | null;
  model: string | null;
  provider?: string | null;
  verdict_counts: Record<string, number> | null;
  stage_ms_total: number | null;
  has_report: boolean;
  /** Started from the console (has console-events.jsonl). */
  console?: boolean;
  findings?: number | null;
  stage_status?: Record<string, string> | null;
  /** From console-request.json: true for a stub-pipeline run; null when not started from the console. */
  stub?: boolean | null;
  /** A console run whose process was gone without a done event (console-interrupted.json). */
  interrupted?: boolean;
  [k: string]: unknown;
}

export interface RunOutcome {
  verdict: Verdict | null;
  execution_status: ExecutionStatus | null;
  reason_code: ReasonCode | null;
  label: LabelValue | null;
  attempt_id: string | null;
}

export interface RunRow {
  rank: number | null;
  finding_id: string;
  category: string | null;
  scanner: string | null;
  check: string | null;
  /** Ranking prediction only; never a verdict. */
  score: number | null;
  test_status: string | null;
  decision: string | null;
  job_state: string | null;
  outcome: RunOutcome | null;
  tries: number | null;
  recipe_kind: string | null;
  review_status: string | null;
  case_id: string | null;
  [k: string]: unknown;
}

export type StageStatus = "running" | "ok" | "skipped" | "failed" | "timeout" | string;

export interface RunStage {
  stage: string;
  status: StageStatus;
  ms: number | null;
  started_at: string | null;
  note?: string | null;
  error?: string | null;
}

/** Stage as parsed by GET /api/runs/{id}: offset from the first started_at and the runner's extra keys. */
export interface RunStageDetail extends RunStage {
  offset_ms: number | null;
  detail: Record<string, unknown> | null;
}

export interface RunReport extends Sourced {
  run_id: string;
  contract: { path?: string | null; sha256?: string | null; solc?: string | null; [k: string]: unknown } | null;
  provider: string | null;
  ranker: string | Record<string, unknown> | null;
  rows: RunRow[];
  findings: unknown;
  stages: RunStage[];
  stage_ms: Record<string, number> | null;
  jobs: {
    jobs?: unknown;
    outcomes?: Record<string, number>;
    resources?: {
      llm_calls?: number | null;
      prompt_tokens?: number | null;
      completion_tokens?: number | null;
      tries?: number | null;
      verifier_ms?: number | null;
      wall_time_ms?: number | null;
    };
    states?: Record<string, number>;
  } | null;
  generation: unknown;
  disclaimer: string | null;
  written_at: string | null;
  [k: string]: unknown;
}

/** GET /api/runs/{id}: report.json as written plus the parsed stages. `report` is null while a run has none. */
export interface RunDetailResponse extends Sourced {
  run_id: string;
  report: RunReport | null;
  stages: RunStageDetail[];
  has_report: boolean;
  stub?: boolean | null;
}

export interface SourceFinding {
  finding_id: string;
  category: string | null;
  check: string | null;
  scanner: string | null;
  impact?: string | null;
  function: string | null;
  contract: string | null;
  path?: string | null;
  /** [start, end] line range, or null when the scanner recorded none. */
  lines: [number, number] | null;
}

export interface RunSource extends Sourced {
  run_id?: string;
  path: string | null;
  text: string | null;
  solc: string | null;
  sha256?: string | null;
  findings: SourceFinding[];
}

export interface Attempt {
  job_id: string | null;
  try: number | null;
  attempt_id: string | null;
  verdict: Verdict | null;
  execution_status: ExecutionStatus | null;
  reason_code: ReasonCode | null;
  label: string | null;
  feedback: string | null;
  ms: number | null;
  verifier_ms: number | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  oracle_id: string | null;
  manifest_sha256: string | null;
  manifest_valid_at_write?: boolean | null;
  has_manifest: boolean;
  /** Copied from verification/<attempt>/replay_comparison.json; null when not recorded. */
  replays?: {
    observation_digests: string[] | null;
    digests_match: boolean | null;
    violated: boolean[] | null;
    evidence_complete: boolean[] | null;
    attribution_ok: boolean[] | null;
  } | null;
  property_id: string | null;
  proposal_author: string | null;
  proposal_description: string | null;
  proposal_steps: unknown[];
}

export interface AttemptsResponse extends Sourced {
  run_id: string;
  attempts: Attempt[];
}

export type Manifest = Record<string, unknown> & Sourced;

export interface RegistryRecord {
  record_id: string | number;
  finding_id?: string | null;
  block: number | null;
  report_hash: string | null;
  manifest_sha256: string | null;
  tx: string | null;
  ok: boolean | null;
  bundle_valid: boolean | null;
  revoked: boolean | null;
  [k: string]: unknown;
}

export interface RunRegistry extends Sourced {
  commitments: unknown;
  verification: unknown;
  records?: RegistryRecord[];
  /** Last registry check started from the console (report/registry-verify.json), or null. */
  console_verify?: unknown;
  [k: string]: unknown;
}

/** Result of a real check command (registry verify / manifest validation). `ok: null` = no result (unknown). */
export interface CheckResult {
  ok: boolean | null;
  records: unknown[];
  problems: unknown[];
  output: string;
  exit_code: number | null;
  status: "completed" | "timeout" | string;
  command: string;
  started_at?: string;
}

export type VerifyRegistryResult = CheckResult;
export type ValidateManifestResult = CheckResult;

/**
 * Event stream (live SSE and recorded replay share this schema).
 * `t` is the UTC ISO time; `offset_ms` is the offset from the run start (absent only on
 * stream-side error / done events and, for live attempts, when the start time is unknown).
 */
interface EventBase {
  t: string;
  offset_ms?: number | null;
}

export type ConsoleEvent =
  | (EventBase & {
      type: "stage";
      stage: string;
      status: StageStatus;
      ms?: number | null;
      note?: string | null;
      error?: string | null;
      detail?: Record<string, unknown> | null;
      /** Repeats a finished stage with detail the runner added afterwards. */
      update?: boolean;
    })
  | (EventBase & {
      type: "attempt";
      job_id: string | null;
      attempt_id: string | null;
      try: number | null;
      verdict: Verdict | null;
      execution_status: ExecutionStatus | null;
      reason_code: ReasonCode | null;
    })
  | (EventBase & { type: "done"; run_id: string; exit_code: number | null; cancelled?: boolean; interrupted?: boolean })
  | (EventBase & { type: "cancelled"; message: string; unfinished?: string[] })
  /** The run process was gone without a done event (server restart): unfinished stages have no outcome. */
  | (EventBase & { type: "interrupted"; message: string; unfinished?: string[] })
  | (EventBase & { type: "error"; message: string });

export interface Replay extends Sourced {
  run_id: string;
  timing_source: string | null;
  events: ConsoleEvent[];
}

export interface DemoContract {
  id: string;
  label: string;
  case_id?: string | null;
  side?: string | null;
  class?: string | null;
  review_status?: string | null;
  path: string;
  sha256: string | null;
  bytes?: number | null;
  description?: string | null;
  /** This fixture's targets in the newest reference re-run (the same file the Verification page reads);
   * null when no re-run file exists. */
  reference_rerun?: DemoRerun | null;
  /** Outcome recorded by the earlier case manifest run (before review). */
  earlier_run?: {
    run_id: string;
    verdict: Verdict | null;
    execution_status: ExecutionStatus | null;
    reason_code: ReasonCode | null;
  } | null;
  expected_note: string | null;
}

export interface DemoRerun {
  run_id: string | null;
  in_rerun: boolean;
  targets: number;
  /** verdict (or execution status when there is no verdict) -> number of targets */
  counts: Record<string, number>;
  target_names: (string | null)[];
}

/** GET /api/preflight: one service check. ok null = not checked / unknown (neutral, never a failure). */
export interface ServiceCheck {
  ok: boolean | null;
  detail: string;
  model?: string;
  host?: string;
}

export interface Preflight extends Sourced {
  ollama: ServiceCheck;
  docker: ServiceCheck;
  foundry: ServiceCheck;
  checked_at: string;
  stub: boolean;
  /** A non-stub run this server started that is still running. */
  active_run_id: string | null;
  note?: string;
}

/** GET /api/stage-estimates?model=: median recorded ms per stage over past console runs with that model. */
export interface StageEstimates extends Sourced {
  model: string | null;
  /** number of past runs used */
  n: number;
  runs: string[];
  stages: Record<string, { median_ms: number; n: number }>;
  note?: string;
}

export interface CancelResult {
  run_id: string;
  cancelled: boolean;
  reason?: string;
  unfinished_stages?: string[];
  exit_code?: number | null;
}

/** GET /api/models/available: choices from pipeline.run defaults plus models seen in past runs. */
export interface AvailableModels extends Sourced {
  providers: string[];
  default_provider: string | null;
  default_models: Record<string, string | null>;
  models_seen_in_runs: Record<string, string[]>;
  top_k_default: number | null;
  /** Always null: whether a model is installed is not checked. */
  availability: null;
  note?: string | null;
}

export interface AuditRequest {
  contract_id?: string;
  source_text?: string;
  filename?: string;
  top_k: number;
  model: string;
  provider: string;
}

export interface AuditStarted {
  run_id: string;
  pid?: number;
  contract_path?: string | null;
  /** True when the run child uses the stub pipeline (tests / dry runs), not the real one. */
  stub?: boolean;
}

/* ------------------------------------------------------------------ */
/* Fetch layer                                                         */
/* ------------------------------------------------------------------ */

export const API_BASE = "/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    public path: string,
    public body: string,
  ) {
    super(`Request to ${path} failed with status ${status}${body ? `: ${body.slice(0, 300)}` : ""}`);
    this.name = "ApiError";
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE}${path}`;
  const res = await fetch(url, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });
  if (!res.ok) {
    let body = "";
    try {
      body = await res.text();
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, url, body);
  }
  return (await res.json()) as T;
}

/** Text endpoint (report.md). */
export async function apiText(path: string): Promise<string> {
  const url = `${API_BASE}${path}`;
  const res = await fetch(url, { headers: { Accept: "text/markdown, text/plain" } });
  if (!res.ok) throw new ApiError(res.status, url, "");
  return res.text();
}

const enc = encodeURIComponent;

export const api = {
  health: () => apiFetch<Health>("/health"),
  overview: () => apiFetch<Overview>("/overview"),
  dataset: () => apiFetch<Dataset>("/dataset"),
  models: () => apiFetch<Models>("/models"),
  availableModels: () => apiFetch<AvailableModels>("/models/available"),
  verification: () => apiFetch<Verification>("/verification"),
  runs: () => apiFetch<RunSummary[]>("/runs"),
  run: (runId: string) => apiFetch<RunDetailResponse>(`/runs/${enc(runId)}`),
  reportMd: (runId: string) => apiText(`/runs/${enc(runId)}/report.md`),
  runSource: (runId: string) => apiFetch<RunSource>(`/runs/${enc(runId)}/source`),
  runAttempts: (runId: string) => apiFetch<AttemptsResponse>(`/runs/${enc(runId)}/attempts`),
  manifest: (runId: string, attemptId: string) =>
    apiFetch<Manifest>(`/runs/${enc(runId)}/manifest/${enc(attemptId)}`),
  registry: (runId: string) => apiFetch<RunRegistry>(`/runs/${enc(runId)}/registry`),
  replay: (runId: string) => apiFetch<Replay>(`/runs/${enc(runId)}/replay`),
  demoContracts: () => apiFetch<DemoContract[]>("/demo-contracts"),
  verifyRegistry: (runId: string) =>
    apiFetch<VerifyRegistryResult>(`/runs/${enc(runId)}/verify-registry`, { method: "POST" }),
  validateManifest: (runId: string, attemptId: string) =>
    apiFetch<ValidateManifestResult>(`/runs/${enc(runId)}/validate-manifest/${enc(attemptId)}`, {
      method: "POST",
    }),
  startAudit: (req: AuditRequest) =>
    apiFetch<AuditStarted>("/audit", { method: "POST", body: JSON.stringify(req) }),
  preflight: (model?: string) => apiFetch<Preflight>(`/preflight${model ? `?model=${enc(model)}` : ""}`),
  stageEstimates: (model?: string | null) =>
    apiFetch<StageEstimates>(`/stage-estimates${model ? `?model=${enc(model)}` : ""}`),
  cancelAudit: (runId: string) => apiFetch<CancelResult>(`/audit/${enc(runId)}/cancel`, { method: "POST" }),
  eventsUrl: (runId: string) => `${API_BASE}/audit/${enc(runId)}/events`,
};

/* ------------------------------------------------------------------ */
/* Query keys + hooks                                                  */
/* ------------------------------------------------------------------ */

export const qk = {
  health: ["health"] as const,
  overview: ["overview"] as const,
  dataset: ["dataset"] as const,
  models: ["models"] as const,
  availableModels: ["models", "available"] as const,
  verification: ["verification"] as const,
  runs: ["runs"] as const,
  run: (id: string) => ["runs", id] as const,
  reportMd: (id: string) => ["runs", id, "report.md"] as const,
  runSource: (id: string) => ["runs", id, "source"] as const,
  runAttempts: (id: string) => ["runs", id, "attempts"] as const,
  manifest: (id: string, a: string) => ["runs", id, "manifest", a] as const,
  registry: (id: string) => ["runs", id, "registry"] as const,
  replay: (id: string) => ["runs", id, "replay"] as const,
  demoContracts: ["demo-contracts"] as const,
  preflight: (model?: string) => ["preflight", model ?? ""] as const,
  stageEstimates: (model?: string | null) => ["stage-estimates", model ?? ""] as const,
};

type Opts<T> = Omit<UseQueryOptions<T, Error>, "queryKey" | "queryFn">;

export const useHealth = (o?: Opts<Health>) =>
  useQuery({ queryKey: qk.health, queryFn: api.health, staleTime: 60_000, ...o });
export const useOverview = (o?: Opts<Overview>) => useQuery({ queryKey: qk.overview, queryFn: api.overview, ...o });
export const useDataset = (o?: Opts<Dataset>) => useQuery({ queryKey: qk.dataset, queryFn: api.dataset, ...o });
export const useModels = (o?: Opts<Models>) => useQuery({ queryKey: qk.models, queryFn: api.models, ...o });
export const useAvailableModels = (o?: Opts<AvailableModels>) =>
  useQuery({ queryKey: qk.availableModels, queryFn: api.availableModels, ...o });
export const useVerification = (o?: Opts<Verification>) =>
  useQuery({ queryKey: qk.verification, queryFn: api.verification, ...o });
export const useRuns = (o?: Opts<RunSummary[]>) => useQuery({ queryKey: qk.runs, queryFn: api.runs, ...o });
export const useRun = (runId: string | undefined, o?: Opts<RunDetailResponse>) =>
  useQuery({ queryKey: qk.run(runId ?? ""), queryFn: () => api.run(runId!), enabled: !!runId, ...o });
export const useReportMd = (runId: string | undefined, o?: Opts<string>) =>
  useQuery({ queryKey: qk.reportMd(runId ?? ""), queryFn: () => api.reportMd(runId!), enabled: !!runId, retry: false, ...o });
export const useRunSource = (runId: string | undefined, o?: Opts<RunSource>) =>
  useQuery({ queryKey: qk.runSource(runId ?? ""), queryFn: () => api.runSource(runId!), enabled: !!runId, ...o });
export const useRunAttempts = (runId: string | undefined, o?: Opts<AttemptsResponse>) =>
  useQuery({
    queryKey: qk.runAttempts(runId ?? ""),
    queryFn: () => api.runAttempts(runId!),
    enabled: !!runId,
    ...o,
  });
export const useManifest = (runId: string | undefined, attemptId: string | undefined | null, o?: Opts<Manifest>) =>
  useQuery({
    queryKey: qk.manifest(runId ?? "", attemptId ?? ""),
    queryFn: () => api.manifest(runId!, attemptId!),
    enabled: !!runId && !!attemptId,
    ...o,
  });
export const useRegistry = (runId: string | undefined, o?: Opts<RunRegistry>) =>
  useQuery({ queryKey: qk.registry(runId ?? ""), queryFn: () => api.registry(runId!), enabled: !!runId, ...o });
export const useReplay = (runId: string | undefined, o?: Opts<Replay>) =>
  useQuery({ queryKey: qk.replay(runId ?? ""), queryFn: () => api.replay(runId!), enabled: !!runId, ...o });
export const useDemoContracts = (o?: Opts<DemoContract[]>) =>
  useQuery({ queryKey: qk.demoContracts, queryFn: api.demoContracts, ...o });

/** Service checks for the header chips and the Run button; refreshed every 30 s. */
export const usePreflight = (model?: string, o?: Opts<Preflight>) =>
  useQuery({
    queryKey: qk.preflight(model),
    queryFn: () => api.preflight(model),
    refetchInterval: 30_000,
    staleTime: 10_000,
    retry: false,
    ...o,
  });

/** Expected stage times (estimate from N past console runs with the same model). Show only when n >= 2. */
export const useStageEstimates = (model: string | null | undefined, o?: Opts<StageEstimates>) =>
  useQuery({ queryKey: qk.stageEstimates(model), queryFn: () => api.stageEstimates(model), ...o });

/** Stop a live run (child process tree); unfinished stages stay unknown. */
export function useCancelAudit() {
  const qc = useQueryClient();
  return useMutation<CancelResult, Error, string>({
    mutationFn: (runId: string) => api.cancelAudit(runId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: qk.runs });
      void qc.invalidateQueries({ queryKey: ["preflight"] });
    },
  });
}

/** JSON body of an ApiError ({error, ...}), or null. */
export function apiErrorBody<T = { error?: string }>(e: unknown): (T & { error?: string }) | null {
  if (!(e instanceof ApiError)) return null;
  try {
    return JSON.parse(e.body) as T & { error?: string };
  } catch {
    return null;
  }
}

/** Start an audit run. On success the runs list is invalidated. */
export function useStartAudit() {
  const qc = useQueryClient();
  return useMutation<AuditStarted, Error, AuditRequest>({
    mutationFn: api.startAudit,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: qk.runs });
    },
  });
}

/** Run the real registry verification for a run. */
export function useVerifyRegistry(runId: string | undefined) {
  const qc = useQueryClient();
  return useMutation<VerifyRegistryResult, Error, void>({
    mutationFn: () => api.verifyRegistry(runId!),
    onSuccess: () => {
      if (runId) void qc.invalidateQueries({ queryKey: qk.registry(runId) });
    },
  });
}

/** Run the real independent manifest validation for one attempt. */
export function useValidateManifest(runId: string | undefined) {
  return useMutation<ValidateManifestResult, Error, string>({
    mutationFn: (attemptId: string) => api.validateManifest(runId!, attemptId),
  });
}

/** `missing` helper: true if the response flagged any path as absent. */
export function hasMissing(r: Sourced | undefined | null): boolean {
  return !!r?.missing && r.missing.length > 0;
}
