import { AlertTriangle, BrainCircuit, GitCommitVertical, History, Layers, ScrollText, Tags } from "lucide-react";
import {
  About,
  DataTable,
  ErrorState,
  HashChip,
  IntervalPlot,
  NotAvailable,
  PageHeader,
  Panel,
  SkeletonBlock,
  SourcesFootnote,
  StatusPill,
  Term,
  type Column,
  WrapId,
  type IntervalDatum,
} from "@/components";
import { useModels, useVerification, type ComparisonRow, type Models, type RegistryEntry } from "@/lib/api";
import { formatDate, formatInterval, formatNumber, formatScore, isAvailable } from "@/lib/format";
import { cn } from "@/lib/utils";

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

const ARM_ORDER = ["C1 XGBoost", "C2 GNN", "severity baseline", "random baseline"];
const POOL_LABEL: Record<string, string> = {
  curated_test: "Curated test",
  test: "Test",
  validation: "Validation",
  solidifi_test: "SolidiFI test",
};
/** Pools containing SolidiFI injected-bug sources (PR-AUC there is inflated relative to curated test). */
const INFLATED_POOLS = ["test", "solidifi_test"];
const isBaseline = (arm: string) => arm.toLowerCase().includes("baseline");
const poolLabel = (p: string) => POOL_LABEL[p] ?? p.replace(/_/g, " ");

function ci(row: ComparisonRow): [number, number] | null {
  return Array.isArray(row.ci95) && isAvailable(row.ci95[0]) && isAvailable(row.ci95[1]) ? [row.ci95[0], row.ci95[1]] : null;
}

const overlaps = (a: [number, number], b: [number, number]) => a[0] <= b[1] && b[0] <= a[1];

export default function ModelsPage() {
  const q = useModels();
  return (
    <>
      <PageHeader
        title="Models"
        description={
          <>
            Ranking models, their <Term k="pr_auc">PR-AUC</Term> against baselines, and the promotion history from the
            model registry.
          </>
        }
      />
      {q.isPending ? (
        <div className="flex flex-col gap-6">
          <SkeletonBlock height={360} />
          <SkeletonBlock height={280} />
          <SkeletonBlock height={320} />
        </div>
      ) : q.isError ? (
        <ErrorState title="Could not load /api/models" error={q.error} onRetry={() => void q.refetch()} />
      ) : (
        <ModelsContent data={q.data} />
      )}
    </>
  );
}

function ModelsContent({ data }: { data: Models }) {
  const comparison = Array.isArray(data.comparison) ? data.comparison : [];
  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-start gap-3 rounded-card border border-border bg-surface-2/50 px-5 py-3 text-sm text-fg-muted">
        <BrainCircuit className="mt-0.5 h-4 w-4 shrink-0 text-fg-subtle" aria-hidden />
        <p>
          PR-AUC is a <Term k="model_score">model-score</Term> metric: it measures how well a model ranks{" "}
          <Term k="finding">findings</Term> against benchmark labels. It is not a verdict on any contract.
        </p>
      </div>
      <CuratedPanel data={data} comparison={comparison} />
      <PoolsPanel data={data} comparison={comparison} />
      <div className="grid grid-cols-1 gap-6 2xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <HistoryPanel data={data} />
        <SnapshotPanel data={data} />
      </div>
      <RulesPanel data={data} />
    </div>
  );
}

/* ------------------------------------------------------------------ */

function CuratedPanel({ data, comparison }: { data: Models; comparison: ComparisonRow[] }) {
  const rows = ARM_ORDER.map((arm) => comparison.find((c) => c.arm === arm && c.pool === "curated_test")).filter(
    (r): r is ComparisonRow => !!r,
  );
  const extra = comparison.filter((c) => c.pool === "curated_test" && !ARM_ORDER.includes(c.arm));
  const all = [...rows, ...extra];
  const plot: IntervalDatum[] = all.map((r) => {
    const c = ci(r);
    return { label: r.arm, mean: r.mean, lo: c?.[0], hi: c?.[1], n: r.n_seeds, muted: isBaseline(r.arm) };
  });

  // Statements derived from the intervals themselves.
  const statements: string[] = [];
  const get = (arm: string) => all.find((r) => r.arm === arm);
  const c1 = get("C1 XGBoost");
  const c2 = get("C2 GNN");
  if (c1 && c2 && ci(c1) && ci(c2)) {
    statements.push(
      overlaps(ci(c1)!, ci(c2)!)
        ? "The C1 XGBoost and C2 GNN 95% intervals overlap: this pool does not separate the two models."
        : "The C1 XGBoost and C2 GNN 95% intervals do not overlap.",
    );
  }
  const baselines = all.filter((r) => isBaseline(r.arm) && ci(r));
  const models = all.filter((r) => !isBaseline(r.arm) && ci(r));
  if (baselines.length && models.length) {
    const allAbove = models.every((m) => baselines.every((b) => ci(m)![0] > ci(b)![1]));
    const anyOverlap = models.some((m) => baselines.some((b) => overlaps(ci(m)!, ci(b)!)));
    statements.push(
      allAbove
        ? "Every model interval lies entirely above every baseline interval."
        : anyOverlap
          ? "At least one model interval overlaps a baseline interval."
          : "Model and baseline intervals do not overlap, but not every model lies above every baseline.",
    );
  }
  const seeds = Array.from(new Set(all.map((r) => r.n_seeds).filter(isAvailable)));
  if (seeds.length > 1) statements.push(`Seed counts differ between arms (${seeds.sort().join(", ")}); see the n column.`);

  const columns: Column<ComparisonRow>[] = [
    {
      id: "arm",
      header: "Arm",
      accessor: (r) => r.arm,
      cell: (r) => (
        <span className="flex items-center gap-2 font-medium text-fg">
          <span
            aria-hidden
            className={cn("h-2.5 w-2.5 rounded-full", isBaseline(r.arm) ? "bg-[#94A3B8]" : "bg-accent")}
          />
          {r.arm}
        </span>
      ),
    },
    {
      id: "model",
      header: "Model id",
      accessor: (r) => (typeof r.model_id === "string" ? r.model_id : null),
      cell: (r) =>
        typeof r.model_id === "string" ? (
          <span className="font-mono text-[length:calc(13px+var(--fs-bump))] text-fg-muted">{r.model_id}</span>
        ) : (
          <span className="text-fg-subtle">baseline (from the promoted C1 run manifest)</span>
        ),
    },
    {
      id: "mean",
      header: "PR-AUC mean",
      align: "right",
      accessor: (r) => r.mean,
      cell: (r) => <span className="tabular font-semibold">{formatScore(r.mean)}</span>,
    },
    { id: "ci", header: "95% interval", align: "right", cell: (r) => <span className="tabular">{formatInterval(r.ci95)}</span> },
    { id: "n", header: "n seeds", align: "right", accessor: (r) => r.n_seeds, mono: true },
  ];

  return (
    <Panel
      data-tour="models-comparison"
      title="Curated test pool: models against baselines"
      icon={BrainCircuit}
      description={
        <>
          PR-AUC seed mean with its 95% <Term k="family_ci">family bootstrap interval</Term>. Shown for C1 XGBoost and C2
          GNN (graph neural network), the promoted models in the registry, and for the severity and random baselines in
          the same setting. Curated test (the SmartBugs Curated sources of the test split) is the reference pool.
        </>
      }
      footer={<SourcesFootnote response={data} />}
    >
      {all.length === 0 ? (
        <NotAvailable label="curated test pool metrics not available" missing={data.missing} />
      ) : (
        <div className="flex flex-col gap-5">
          <IntervalPlot data={plot} labelWidth={150} ariaLabel="PR-AUC on the curated test pool with 95% intervals" />
          {statements.length ? (
            <ul className="flex flex-col gap-1 text-sm text-fg-muted">
              {statements.map((s) => (
                <li key={s} className="flex gap-2">
                  <span aria-hidden className="text-fg-subtle">
                    ·
                  </span>
                  {s}
                </li>
              ))}
            </ul>
          ) : null}
          <DataTable rows={all} columns={columns} getRowId={(r) => `${r.arm}-${r.pool}`} caption="Curated test pool PR-AUC" />
        </div>
      )}
    </Panel>
  );
}

/* ------------------------------------------------------------------ */

function PoolsPanel({ data, comparison }: { data: Models; comparison: ComparisonRow[] }) {
  const arms = [
    ...ARM_ORDER.filter((a) => comparison.some((c) => c.arm === a)),
    ...Array.from(new Set(comparison.map((c) => c.arm))).filter((a) => !ARM_ORDER.includes(a)),
  ];
  const pools = ["validation", "test", "curated_test"];
  // Pools that hold SolidiFI (injected-bug) sources: "test" is the whole test split (SmartBugs Curated and
  // SolidiFI sources, triage/p43_train.py pools()); "solidifi_test" is its SolidiFI part only.
  const inflated = Array.from(new Set(comparison.map((c) => c.pool))).filter((p) => INFLATED_POOLS.includes(p));
  return (
    <Panel
      title="Validation against test, per arm"
      icon={Layers}
      description="The same metric on each evaluation pool. Validation is used for promotion; test and curated test are reported only. A gap between validation and the test pools is visible here."
      footer={<SourcesFootnote response={data} />}
    >
      {inflated.length ? (
        <div className="mb-4 flex items-start gap-3 rounded-md border border-border-strong bg-surface-2/60 px-4 py-3 text-sm text-fg-muted">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-fg-subtle" aria-hidden />
          <p className="measure">
            <span className="font-semibold text-fg">Inflated pool{inflated.length > 1 ? "s" : ""}: </span>
            {inflated.map((p) => (p === "test" ? "Test (the whole test split)" : poolLabel(p))).join(", ")} include{inflated.length > 1 ? "" : "s"} SolidiFI sources, whose bugs
            are injected into otherwise unchanged contracts at annotated locations. Those findings are typically easier to
            rank, so PR-AUC on {inflated.length > 1 ? "these pools" : "this pool"} is higher than on curated test. It
            overstates ranking quality on real contracts. Read curated test as the reference figure.
          </p>
        </div>
      ) : null}
      {arms.length === 0 ? (
        <NotAvailable label="pool metrics not available" missing={data.missing} />
      ) : (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          {arms.map((arm) => {
            const rows = pools.map((p) => comparison.find((c) => c.arm === arm && c.pool === p));
            const plot: IntervalDatum[] = rows
              .map((r, i) => {
                if (!r) return null;
                const c = ci(r);
                return { label: poolLabel(pools[i]!), mean: r.mean, lo: c?.[0], hi: c?.[1], n: r.n_seeds, muted: isBaseline(arm) };
              })
              .filter((d): d is NonNullable<typeof d> => d !== null);
            const absent = pools.filter((_, i) => !rows[i] || !isAvailable(rows[i]!.mean));
            return (
              <div key={arm} className="rounded-md border border-border bg-surface-2/30 p-4">
                <div className="mb-1 flex items-center justify-between gap-2">
                  <h3 className="font-semibold text-fg">{arm}</h3>
                  {isBaseline(arm) ? <span className="text-xs text-fg-subtle">baseline</span> : null}
                </div>
                <IntervalPlot data={plot} labelWidth={110} height={Math.max(150, plot.length * 46 + 40)} />
                <dl className="mt-2 grid grid-cols-3 gap-2 text-sm">
                  {pools.map((p, i) => (
                    <div key={p} className="flex flex-col">
                      <dt className="text-xs text-fg-subtle">{poolLabel(p)}</dt>
                      <dd className="tabular text-fg">
                        {rows[i] && isAvailable(rows[i]!.mean) ? (
                          <>
                            {formatScore(rows[i]!.mean)}
                            <span className="ml-1 text-xs text-fg-subtle">n={rows[i]!.n_seeds ?? "?"}</span>
                            {INFLATED_POOLS.includes(p) ? <span className="ml-1 text-xs text-fg-subtle">(inflated)</span> : null}
                          </>
                        ) : (
                          <NotAvailable />
                        )}
                      </dd>
                    </div>
                  ))}
                </dl>
                {absent.length ? (
                  <p className="mt-2 text-xs text-fg-subtle">Not recorded for: {absent.map(poolLabel).join(", ")}.</p>
                ) : null}
              </div>
            );
          })}
        </div>
      )}
    </Panel>
  );
}

/* ------------------------------------------------------------------ */

function HistoryPanel({ data }: { data: Models }) {
  const entries = [...(Array.isArray(data.entries) ? data.entries : [])].sort((a, b) => (b.seq ?? 0) - (a.seq ?? 0));
  return (
    <Panel
      title="Promotion history"
      icon={History}
      description="Every registry entry, newest first. Each entry is hash-chained by its entry sha256."
      footer={<SourcesFootnote response={data} />}
    >
      {entries.length === 0 ? (
        <NotAvailable label="registry entries not available" missing={data.missing} />
      ) : (
        <ol className="relative flex flex-col gap-4 border-l border-border pl-6">
          {entries.map((e) => (
            <HistoryItem key={`${e.seq}-${e.model_id}`} e={e} />
          ))}
        </ol>
      )}
    </Panel>
  );
}

function HistoryItem({ e }: { e: RegistryEntry }) {
  const decision = isObj(e.decision) ? (e.decision as Obj) : {};
  const current = (e as Obj).current === true;
  const created = typeof (e as Obj).created === "string" ? ((e as Obj).created as string) : null;
  const delta = typeof decision.delta === "number" ? decision.delta : null;
  const cand = typeof decision.candidate_val_pr_auc === "number" ? decision.candidate_val_pr_auc : null;
  const base = typeof decision.baseline_val_pr_auc === "number" ? decision.baseline_val_pr_auc : null;
  const compared = typeof decision.compared_against === "string" ? decision.compared_against : null;
  return (
    <li className="relative">
      <span
        aria-hidden
        className={cn(
          "absolute -left-[31px] top-1.5 flex h-3.5 w-3.5 items-center justify-center rounded-full border-2 border-surface",
          e.promoted ? "bg-accent" : "bg-border-strong",
        )}
      />
      <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-2/40 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-xs text-fg-subtle">#{e.seq}</span>
          <span className="rounded-sm border border-border-strong px-1.5 text-xs font-semibold text-fg-muted">{e.kind}</span>
          <span className="min-w-0 break-all font-mono text-sm text-fg">{e.model_id}</span>
          <StatusPill
            status={e.promoted ? "ok" : "not promoted"}
            label={e.promoted ? "promoted" : "not promoted"}
            tone={e.promoted ? "accent" : "neutral"}
          />
          {current ? <StatusPill status="ok" label="current" tone="active" /> : null}
        </div>
        <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-fg-muted">
          <span>
            <span className="text-fg-subtle">Registered </span>
            {formatDate(created)}
          </span>
          <span>
            <span className="text-fg-subtle">Rule </span>
            <span className="font-mono">{typeof decision.rule_id === "string" ? decision.rule_id : "not available"}</span>
          </span>
          {cand !== null ? (
            <span className="tabular">
              <span className="text-fg-subtle">Validation PR-AUC </span>
              {formatScore(cand)}
              {base !== null ? <span className="text-fg-subtle"> vs {formatScore(base)}</span> : null}
              {delta !== null ? (
                <span className="text-fg-subtle">
                  {" "}
                  (delta {delta >= 0 ? "+" : ""}
                  {formatNumber(delta, 3)})
                </span>
              ) : null}
            </span>
          ) : null}
          {isObj(e.label_snapshot) && typeof e.label_snapshot.version === "string" ? (
            <span>
              <span className="text-fg-subtle">Label snapshot </span>
              <span className="font-mono">{e.label_snapshot.version}</span>
            </span>
          ) : (
            <span>
              <span className="text-fg-subtle">Label snapshot </span>none recorded
            </span>
          )}
        </div>
        {typeof decision.reason === "string" ? <p className="text-sm text-fg">{decision.reason}</p> : null}
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <HashChip value={e.entry_sha256 ?? null} label="entry" />
          {compared ? (
            <span className="flex items-center gap-1 text-xs text-fg-subtle">
              <GitCommitVertical className="h-3.5 w-3.5" aria-hidden />
              compared against <span className="font-mono">{compared}</span>
            </span>
          ) : null}
        </div>
      </div>
    </li>
  );
}

/* ------------------------------------------------------------------ */

function SnapshotPanel({ data }: { data: Models }) {
  const v = useVerification();
  const promoted = (["C1", "C2"] as const).map((k) => ({ kind: k, e: data.promoted?.[k] ?? null }));
  const snapshots = v.data?.snapshots ?? [];
  const latest = snapshots.find((s) => s.latest) ?? null;
  return (
    <Panel
      title="Label snapshot in use"
      icon={Tags}
      description={
        <>
          The <Term k="label_snapshot">label snapshot</Term> each promoted model was trained with, against the newest
          snapshot built.
        </>
      }
      footer={<SourcesFootnote sources={[...sourcePathsOf(data), ...(v.data ? sourcePathsOf(v.data).filter((p) => p.includes("labels")) : [])]} />}
    >
      <div className="flex flex-col gap-3">
        {promoted.map(({ kind, e }) => {
          const snap = e && isObj(e.label_snapshot) ? (e.label_snapshot as Obj) : null;
          const version = snap && typeof snap.version === "string" ? snap.version : null;
          const sha = snap && typeof snap.labels_sha256 === "string" ? snap.labels_sha256 : null;
          return (
            <div key={kind} className="flex flex-col gap-2 rounded-md border border-border bg-surface-2/40 px-4 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="eyebrow">Promoted {kind}</span>
                {e ? <span className="break-all font-mono text-xs text-fg-subtle">{e.model_id}</span> : null}
              </div>
              {!e ? (
                <NotAvailable label="no promoted model recorded" />
              ) : version ? (
                <div className="flex flex-wrap items-center gap-3">
                  <span className="text-2xl font-semibold text-fg">{version}</span>
                  <HashChip value={sha} label="labels" />
                </div>
              ) : (
                <NotAvailable label="no label snapshot recorded" />
              )}
            </div>
          );
        })}
        <div className="flex flex-col gap-2 rounded-md border border-accent/30 bg-accent/5 px-4 py-3">
          <span className="eyebrow">Latest snapshot built</span>
          {v.isPending ? (
            <SkeletonBlock lines={2} />
          ) : v.isError ? (
            <NotAvailable label="could not load /api/verification" />
          ) : latest ? (
            <div className="flex flex-wrap items-baseline gap-3">
              <span className="text-2xl font-semibold text-fg">{latest.version}</span>
              <span className="text-sm text-fg-muted">built {formatDate(latest.built_at)}</span>
            </div>
          ) : (
            <NotAvailable label="no snapshot marked latest" />
          )}
          {latest &&
          promoted.some(({ e }) => e && isObj(e.label_snapshot) && e.label_snapshot.version && e.label_snapshot.version !== latest.version) ? (
            <p className="measure text-base text-fg-muted">
              The promoted models use an earlier snapshot than the latest one. See Verification for the counts in each
              snapshot.
            </p>
          ) : null}
        </div>
      </div>
    </Panel>
  );
}

function sourcePathsOf(r: { sources?: unknown }): string[] {
  return Array.isArray(r.sources) ? r.sources.filter((s): s is string => typeof s === "string") : [];
}

/* ------------------------------------------------------------------ */

function RulesPanel({ data }: { data: Models }) {
  const rules = isObj(data.rules) ? Object.entries(data.rules) : [];
  if (!rules.length) return null;
  const prom = isObj(data.promoted) ? (data.promoted as Record<string, unknown>) : {};
  const kinds = (["C1", "C2"] as const).filter((k) => isObj(prom[k]));
  return (
    <Panel
      title="Promotion rules"
      icon={ScrollText}
      description="The promoted model per kind and its curated test PR-AUC; the recorded rule text is under About this."
      footer={<SourcesFootnote response={data} />}
    >
      <div className="flex flex-col gap-4">
        {kinds.length ? (
          <ul className="flex flex-col gap-2">
            {kinds.map((k) => {
              const e = prom[k] as Record<string, unknown>;
              const pr = isObj(e.curated_pr_auc) ? (e.curated_pr_auc as { mean?: number | null; ci95?: number[] | null }) : null;
              return (
                <li key={k} className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <span className="text-sm font-semibold text-fg">{k} promoted</span>
                  <WrapId value={String(e.model_id ?? "model id not recorded")} coarse className="text-sm text-fg" />
                  <span className="text-sm text-fg-muted">
                    curated test PR-AUC{" "}
                    {pr && isAvailable(pr.mean) ? (
                      <>
                        <span className="tabular font-semibold text-fg">{formatScore(pr.mean)}</span>{" "}
                        <span className="tabular">({formatInterval(pr.ci95 ?? null)})</span>
                      </>
                    ) : (
                      <NotAvailable />
                    )}
                  </span>
                </li>
              );
            })}
          </ul>
        ) : (
          <NotAvailable label="no promoted model recorded" />
        )}
        <About>
          <ul className="flex flex-col gap-3">
            {rules.map(([id, text]) => (
              <li key={id} className="flex flex-col gap-1">
                <span className="font-mono text-sm text-accent">{id}</span>
                <p>{typeof text === "string" ? text : JSON.stringify(text)}</p>
              </li>
            ))}
          </ul>
        </About>
      </div>
    </Panel>
  );
}

