/**
 * "Where the figures come from": one card per API endpoint the console reads, with counts taken from the
 * live response and the files it read (its `sources`). Each card loads, fails and retries on its own.
 */
import { Link } from "react-router-dom";
import { ErrorState, NotAvailable, SkeletonBlock, SourcesFootnote } from "@/components";
import {
  sourcePaths,
  useDataset,
  useHealth,
  useModels,
  useOverview,
  useRuns,
  useVerification,
} from "@/lib/api";
import { formatInt, isAvailable } from "@/lib/format";

interface Stat {
  label: string;
  value: number | string | null | undefined;
}

function StatList({ stats }: { stats: Stat[] }) {
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
      {stats.map((s) => (
        <div key={s.label} className="flex min-w-0 flex-col">
          <dt className="text-xs text-fg-subtle">{s.label}</dt>
          <dd className="tabular text-base font-semibold text-fg">
            {typeof s.value === "string" ? <span className="break-all font-mono text-sm">{s.value}</span> : isAvailable(s.value) ? formatInt(s.value) : <NotAvailable />}
          </dd>
        </div>
      ))}
    </dl>
  );
}

interface QueryLike {
  isPending: boolean;
  isError: boolean;
  error: unknown;
  refetch: () => unknown;
}

function SourceCard({
  endpoint,
  page,
  pageLabel,
  what,
  q,
  stats,
  sources,
  missing,
  sourcesNote,
}: {
  endpoint: string;
  page: string;
  pageLabel: string;
  what: string;
  q: QueryLike;
  stats: () => Stat[];
  sources: () => string[];
  missing?: () => string[];
  sourcesNote?: string;
}) {
  return (
    <article className="flex min-w-0 flex-col gap-3 rounded-md border border-border bg-surface-2/40 p-4">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-mono text-sm font-semibold text-fg">GET {endpoint}</span>
        <Link
          to={page}
          className="text-sm text-accent hover:underline focus-visible:rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          {pageLabel}
        </Link>
      </header>
      <p className="text-sm text-fg-muted">{what}</p>
      {q.isPending ? (
        <SkeletonBlock lines={3} />
      ) : q.isError ? (
        <ErrorState compact title={`Could not load ${endpoint}`} error={q.error} onRetry={() => void q.refetch()} />
      ) : (
        <>
          <StatList stats={stats()} />
          {sourcesNote ? <p className="text-xs text-fg-subtle">{sourcesNote}</p> : null}
          <SourcesFootnote sources={sources()} missing={missing?.()} />
        </>
      )}
    </article>
  );
}

export function DataSources() {
  const overview = useOverview();
  const dataset = useDataset();
  const verification = useVerification();
  const models = useModels();
  const runs = useRuns();
  const health = useHealth();
  const root = health.data?.artifacts_root ?? null;
  const strs = (v: unknown): string[] => (Array.isArray(v) ? v.filter((s): s is string => typeof s === "string") : []);

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-2 2xl:grid-cols-3">
      <SourceCard
        endpoint="/api/overview"
        page="/"
        pageLabel="Overview"
        what="Headline figures: funnel totals, case counts, verifier positives, promoted models, recent runs."
        q={overview}
        stats={() => {
          const k = overview.data!.kpis;
          return [
            { label: "Reference cases", value: k?.cases_total },
            { label: "Validated cases", value: k?.validated_cases },
            { label: "Recent runs listed", value: overview.data!.recent_runs?.length ?? null },
            { label: "Latest label snapshot", value: k?.latest_snapshot ?? null },
          ];
        }}
        sources={() => sourcePaths(overview.data)}
        missing={() => strs(overview.data?.missing)}
      />
      <SourceCard
        endpoint="/api/dataset"
        page="/dataset"
        pageLabel="Dataset"
        what="Corpus inventory, scan funnel, splits, compiler versions and corpus provenance."
        q={dataset}
        stats={() => {
          const d = dataset.data!;
          const list = Array.isArray(d.sources_list) ? d.sources_list : [];
          return [
            { label: "Raw unique sources", value: d.funnel?.raw_unique ?? null },
            { label: "Scan set", value: d.funnel?.scan_set ?? null },
            { label: "Corpora listed", value: list.length },
            { label: "Corpora obtained", value: list.filter((s) => s.status === "ok").length },
          ];
        }}
        sources={() => sourcePaths(dataset.data)}
        missing={() => strs(dataset.data?.missing)}
      />
      <SourceCard
        endpoint="/api/verification"
        page="/verification"
        pageLabel="Verification"
        what="Reference cases with faulty / patched outcomes, the newest reference re-run, label snapshots and generated recipes."
        q={verification}
        stats={() => {
          const v = verification.data!;
          return [
            { label: "Cases", value: Array.isArray(v.cases) ? v.cases.length : null },
            { label: "Label snapshots", value: Array.isArray(v.snapshots) ? v.snapshots.length : null },
            { label: "Variants accepted", value: v.kpis?.variants_total ?? null },
            { label: "Reference re-run", value: v.reference_rerun?.run_id ?? null },
          ];
        }}
        sources={() => sourcePaths(verification.data)}
        missing={() => strs(verification.data?.missing)}
      />
      <SourceCard
        endpoint="/api/models"
        page="/models"
        pageLabel="Models"
        what="Model registry entries, promoted models and the PR-AUC comparison with the baselines."
        q={models}
        stats={() => {
          const m = models.data!;
          const pools = new Set((m.comparison ?? []).map((c) => c.pool));
          return [
            { label: "Registry entries", value: Array.isArray(m.entries) ? m.entries.length : null },
            { label: "Entries ever promoted (current and earlier)", value: Array.isArray(m.entries) ? m.entries.filter((e) => e.promoted).length : null },
            { label: "Comparison rows", value: Array.isArray(m.comparison) ? m.comparison.length : null },
            { label: "Evaluation pools", value: pools.size },
          ];
        }}
        sources={() => sourcePaths(models.data)}
        missing={() => strs(models.data?.missing)}
      />
      <SourceCard
        endpoint="/api/runs"
        page="/runs"
        pageLabel="Runs"
        what="Every recorded pipeline run with a report, plus console runs still in progress."
        q={runs}
        stats={() => {
          const r = runs.data ?? [];
          return [
            { label: "Runs listed", value: r.length },
            { label: "With a report", value: r.filter((x) => x.has_report).length },
            { label: "Started from the console", value: r.filter((x) => x.console === true).length },
            { label: "Stub-pipeline runs", value: r.filter((x) => x.stub === true).length },
          ];
        }}
        sources={() =>
          root ? (runs.data ?? []).filter((x) => x.has_report).map((x) => `${root.replace(/[\\/]+$/, "")}/${x.run_id}/report.json`) : []
        }
        sourcesNote={
          root
            ? "This endpoint does not list its files; the paths below are each run's report.json under the artifacts root from /api/health."
            : "This endpoint does not list its files; each run is read from artifacts/<run_id>/report.json (artifacts root not available)."
        }
      />
    </div>
  );
}
