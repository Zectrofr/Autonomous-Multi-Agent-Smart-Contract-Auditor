/**
 * View model for the Run detail page, built from GET /api/runs/{id} and /attempts.
 */
import type { Attempt, AttemptsResponse, RunDetailResponse, RunReport, RunRow, RunStageDetail } from "./api";

type Obj = Record<string, unknown>;

const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

export type RunStageView = RunStageDetail;

export interface RunView {
  runId: string;
  report: RunReport;
  stages: RunStageView[];
  rows: RunRow[];
  sources: unknown[];
  missing: string[];
}

/** Null when the run has no report.json yet. */
export function normaliseRun(data: RunDetailResponse | undefined, runId: string): RunView | null {
  if (!data?.report) return null;
  const report = data.report;
  return {
    runId: report.run_id ?? data.run_id ?? runId,
    report,
    stages: data.stages ?? [],
    rows: Array.isArray(report.rows) ? report.rows : [],
    sources: data.sources ?? [],
    missing: data.missing ?? [],
  };
}

export type AttemptView = Attempt;

export function normaliseAttempts(data: AttemptsResponse | undefined): AttemptView[] {
  return data?.attempts ?? [];
}

/** Reads a nested string field, or null. */
export function str(v: unknown): string | null {
  return typeof v === "string" && v.length > 0 ? v : null;
}

export function num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

export { isObj };
