/**
 * Normalisers for the run endpoints. The API wraps some payloads
 * (`/runs/{id}` -> {report, stages}, `/runs/{id}/attempts` -> {attempts}); these
 * helpers accept either the wrapped or the flat shape so pages stay tolerant.
 */
import type { Attempt, RunReport, RunRow, RunStage } from "./api";

type Obj = Record<string, unknown>;

const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

export interface RunStageView extends RunStage {
  offset_ms?: number | null;
  detail?: Obj | null;
}

export interface RunView {
  runId: string;
  report: RunReport & Obj;
  stages: RunStageView[];
  rows: RunRow[];
  sources: unknown[];
  missing: string[];
}

export function normaliseRun(data: unknown, runId: string): RunView | null {
  if (!isObj(data)) return null;
  const report = (isObj(data.report) ? data.report : data) as RunReport & Obj;
  const stagesRaw = Array.isArray(data.stages) ? data.stages : Array.isArray(report.stages) ? report.stages : [];
  return {
    runId: String(report.run_id ?? data.run_id ?? runId),
    report,
    stages: stagesRaw as RunStageView[],
    rows: Array.isArray(report.rows) ? report.rows : [],
    sources: Array.isArray(data.sources) ? data.sources : [],
    missing: Array.isArray(data.missing) ? (data.missing as unknown[]).filter((m): m is string => typeof m === "string") : [],
  };
}

export interface AttemptView extends Attempt {
  label?: string | null;
  feedback?: string | null;
  verifier_ms?: number | null;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  oracle_id?: string | null;
  manifest_sha256?: string | null;
  has_manifest?: boolean | null;
  property_id?: string | null;
  proposal_description?: string | null;
  proposal_author?: string | null;
}

export function normaliseAttempts(data: unknown): AttemptView[] {
  if (Array.isArray(data)) return data as AttemptView[];
  if (isObj(data) && Array.isArray(data.attempts)) return data.attempts as AttemptView[];
  return [];
}

/** Reads a nested string field, or null. */
export function str(v: unknown): string | null {
  return typeof v === "string" && v.length > 0 ? v : null;
}

export function num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

export { isObj };
