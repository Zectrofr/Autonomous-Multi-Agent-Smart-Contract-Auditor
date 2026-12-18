import * as React from "react";
import { Link } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import {
  Activity,
  ArrowRight,
  BrainCircuit,
  Database,
  FileCode2,
  Filter,
  GraduationCap,
  History,
  Layers,
  ListOrdered,
  PlayCircle,
  ScanSearch,
  ShieldCheck,
  Sigma,
  Stamp,
  Tag,
  Workflow,
} from "lucide-react";
import {
  EmptyState,
  ErrorState,
  KpiCard,
  KpiGrid,
  NotAvailable,
  Panel,
  SkeletonBlock,
  SourcesFootnote,
  VerdictBadge,
  useTopBar,
  RunIdChip,
  Term,
  WrapId,
} from "@/components";
import { Button } from "@/components/ui/button";
import { PipelineDiagram, type PipelineNode } from "@/components/console/PipelineDiagram";
import { sourcePaths, useDataset, useOverview, useRuns, type RunSummary } from "@/lib/api";
import { formatDate, formatInt, formatInterval, formatMs, formatRelative, formatShare, isAvailable } from "@/lib/format";
import { verdictCountLabel } from "@/lib/verdicts";
import { defaultReplayRun } from "@/lib/run";

/** First source path containing `needle` (so KPI tooltips name the real file read). */
function pick(paths: string[], needle: string): string | undefined {
  return paths.find((p) => p.replace(/\\/g, "/").includes(needle));
}

function Hero({ replayRunId }: { replayRunId: string | undefined }) {
  const reduce = useReducedMotion();
  return (
    <section className="relative overflow-hidden rounded-card border border-border bg-surface px-10 py-9 shadow-card">
      <div
        aria-hidden
        className="pointer-events-none absolute -right-40 -top-40 h-[420px] w-[620px] rounded-full opacity-60"
        style={{ background: "radial-gradient(closest-side, rgb(var(--accent) / 0.16), transparent)" }}
      />
      <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-accent/70 to-transparent" />
      <div className="relative flex flex-wrap items-end justify-between gap-8">
        <div className="flex min-w-0 max-w-3xl flex-col gap-4">
          <motion.h1
            className="text-[length:calc(56px+var(--fs-bump))] font-bold leading-none tracking-[0.14em] text-fg"
            initial={reduce ? false : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4 }}
          >
            AMASCA
          </motion.h1>
          <p className="text-xl leading-8 text-fg-muted">
            Autonomous multi-agent smart contract auditor: <span className="text-fg">scan</span>,{" "}
            <span className="text-fg">rank</span>, generate a{" "}
            <Term k="check_sequence" className="text-fg">
              check sequence
            </Term>
            ,{" "}
            <span className="text-fg">verify by fresh replay</span>, <span className="text-fg">record</span>,{" "}
            <span className="text-fg">learn</span>.
          </p>
          <p className="measure text-base text-fg-muted">
            Every figure on this console is read from the recorded artifacts. <Term k="model_score">Model scores</Term>{" "}
            rank <Term k="finding">findings</Term>; only the <Term k="oracle">independent oracle</Term> plus a fresh replay
            confirms one. Untested or failed work stays unknown.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-3">
          <Button asChild size="lg">
            <Link to="/audit">
              <ScanSearch aria-hidden />
              Start an audit
            </Link>
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link to={replayRunId ? `/audit?replay=${encodeURIComponent(replayRunId)}` : "/audit?mode=replay"}>
              <PlayCircle aria-hidden />
              Replay a recorded run
            </Link>
          </Button>
        </div>
      </div>
    </section>
  );
}

function VerdictCounts({ counts }: { counts: Record<string, number> | null | undefined }) {
  if (!counts) return <NotAvailable />;
  const items: React.ReactNode[] = [];
  if (counts.CONFIRMED)
    items.push(
      <span key="c" className="inline-flex items-center gap-1.5">
        <VerdictBadge verdict="CONFIRMED" size="sm" />
        <span className="tabular text-sm text-fg-muted">x {formatInt(counts.CONFIRMED)}</span>
      </span>,
    );
  if (counts.UNCONFIRMED)
    items.push(
      <span key="u" className="inline-flex items-center gap-1.5">
        <VerdictBadge verdict="UNCONFIRMED" size="sm" />
        <span className="tabular text-sm text-fg-muted">x {formatInt(counts.UNCONFIRMED)}</span>
      </span>,
    );
  if (counts.VERIFIED_NEGATIVE_SCOPE)
    items.push(
      <span key="v" className="inline-flex items-center gap-1.5">
        <VerdictBadge verdict="VERIFIED_NEGATIVE_SCOPE" size="sm" />
        <span className="tabular text-sm text-fg-muted">x {formatInt(counts.VERIFIED_NEGATIVE_SCOPE)}</span>
      </span>,
    );
  if (counts.no_verdict)
    items.push(
      <span key="n" className="inline-flex items-center gap-1.5">
        <VerdictBadge verdict={null} size="sm" />
        <span className="tabular text-sm text-fg-muted">x {formatInt(counts.no_verdict)}</span>
      </span>,
    );
  if (!items.length) return <span className="text-sm text-fg-subtle">no rows</span>;
  return <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">{items}</div>;
}

function RecentRuns({ runs }: { runs: RunSummary[] }) {
  if (!runs.length)
    return <EmptyState compact icon={History} title="No recorded runs" description="Runs appear here once a report.json with rows exists." />;
  return (
    <ul className="flex flex-col divide-y divide-border">
      {runs.map((r) => (
        <li key={r.run_id} className="grid grid-cols-[minmax(0,1.3fr)_minmax(0,1.4fr)_auto] items-center gap-4 px-6 py-3">
          <div className="flex min-w-0 flex-col gap-0.5">
            <Link
              to={`/runs/${encodeURIComponent(r.run_id)}`}
              className="truncate font-mono text-sm font-semibold text-fg hover:text-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              title={r.run_id}
            >
              {r.run_id}
            </Link>
            <span className="truncate text-xs text-fg-subtle" title={r.contract_path ?? undefined}>
              {r.contract_path ?? "contract path not recorded"}
            </span>
          </div>
          <VerdictCounts counts={r.verdict_counts} />
          <div className="flex flex-col items-end gap-0.5 text-right">
            <span className="text-sm text-fg-muted" title={formatDate(r.written_at)}>
              {formatRelative(r.written_at)}
            </span>
            <span className="text-xs text-fg-subtle">
              {r.model ?? "model not recorded"} · {formatMs(r.stage_ms_total)}
            </span>
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function OverviewPage() {
  const overview = useOverview();
  const dataset = useDataset();
  const runs = useRuns();

  useTopBar({ subtitle: "Pipeline status from the recorded artifacts" }, []);
  React.useEffect(() => {
    const prev = document.title;
    document.title = "Overview | AMASCA Console";
    return () => {
      document.title = prev;
    };
  }, []);

  const k = overview.data?.kpis;
  const paths = sourcePaths(overview.data);
  const missing = overview.data?.missing ?? [];
  const miss = (needle: string) => missing.filter((m) => m.includes(needle));
  const c1 = k?.promoted?.C1 ?? null;
  const c2 = k?.promoted?.C2 ?? null;
  const indexStats = (dataset.data?.index_stats ?? null) as Record<string, number | null> | null;
  const normalised = indexStats?.unique_normalised_total ?? null;
  const replayRun = defaultReplayRun(runs.data ?? overview.data?.recent_runs);
  const loading = overview.isPending;
  const lr = overview.data?.latest_run ?? null;
  const verdictText = (v: Record<string, number> | undefined) =>
    Object.entries(v ?? {})
      .map(([k, c]) => `${verdictCountLabel(k)} ${formatInt(c)}`)
      .join(", ") || "no verdict recorded";
  const runLine = lr ? (
    <span className="flex min-w-0 items-center gap-1">
      run <RunIdChip value={lr.run_id} />
    </span>
  ) : null;

  const nodes: PipelineNode[] = [
    {
      id: "scan",
      title: "Scan",
      caption: "Static analysers report candidate findings per source.",
      icon: ScanSearch,
      value: isAvailable(k?.findings) ? formatInt(k!.findings) : null,
      valueLabel: isAvailable(k?.findings) ? `findings over ${formatInt(k?.scanned)} scanned sources` : "findings: not available",
      source: pick(paths, "funnel.json"),
    },
    {
      id: "rank",
      title: "Rank",
      caption: (
        <>
          A trained model orders findings by score (a prediction, not a verdict).
        </>
      ),
      icon: ListOrdered,
      value: c1?.model_id ? "C1 XGBoost (promoted)" : null,
      valueLabel: c1?.model_id ? "ranking model" : "promoted model: not available",
      detail: c1?.model_id ? <WrapId value={c1.model_id} coarse /> : null,
      source: pick(paths, "registry.json"),
    },
    {
      id: "check",
      title: "Check sequence",
      caption: (
        <>
          An agent proposes a check sequence for an <Term k="actor">actor</Term> against the target contract.
        </>
      ),
      icon: Workflow,
      value: lr && isAvailable(lr.attempts) ? `${formatInt(lr.attempts)} ${lr.attempts === 1 ? "attempt" : "attempts"}` : null,
      valueLabel: lr && isAvailable(lr.attempts) ? `${verdictText(lr.verdicts)}${isAvailable(lr.tries) ? `; ${formatInt(lr.tries)} ${lr.tries === 1 ? "try" : "tries"}` : ""}` : "Recorded per run: see Runs and Audit",
      detail: runLine,
      source: lr ? `artifacts/${lr.run_id}/report.json` : undefined,
    },
    {
      id: "verify",
      title: "Verify",
      caption: (
        <>
          Independent oracle plus two fresh replays with matching <Term k="replay_digest">digests</Term> decide{" "}
          <Term k="CONFIRMED">Confirmed</Term>.
        </>
      ),
      icon: ShieldCheck,
      value: isAvailable(k?.validated_cases) ? `${formatInt(k!.validated_cases)} of ${formatInt(k?.cases_total)}` : null,
      valueLabel: isAvailable(k?.validated_cases) ? "verification cases validated" : "validated cases: not available",
      source: pick(paths, "auto_validation.json"),
    },
    {
      id: "registry",
      title: "Registry",
      caption: (
        <>
          <Term k="evidence_manifest">Evidence manifests</Term> are hashed and committed as{" "}
          <Term k="registry_record">registry records</Term>, then re-verified.
        </>
      ),
      icon: Stamp,
      value: lr ? (lr.registry.ok === true ? "verified: yes" : lr.registry.ok === false ? "verified: no" : "verified: unknown") : null,
      valueLabel: lr
        ? `${isAvailable(lr.registry.records) ? `${formatInt(lr.registry.records)} ${lr.registry.records === 1 ? "record" : "records"}` : "records not recorded"}${lr.registry.checked_at ? `, checked ${formatDate(lr.registry.checked_at, { dateOnly: true })}` : ""}`
        : "Recorded per run: see Runs and Audit",
      detail: runLine,
      source: lr ? `artifacts/${lr.run_id}/${lr.registry.source}` : undefined,
    },
    {
      id: "learn",
      title: "Learn",
      caption: (
        <>
          Verifier outcomes become labels in a versioned <Term k="label_snapshot">label snapshot</Term> for retraining.
        </>
      ),
      icon: GraduationCap,
      value: k?.latest_snapshot ? `snapshot ${k.latest_snapshot}` : null,
      valueLabel: isAvailable(k?.verifier_positives)
        ? `${formatInt(k!.verifier_positives)} verifier positives`
        : "label snapshot: not available",
      source: pick(paths, "/labels/"),
    },
  ];

  return (
    <div className="flex flex-col gap-6">
      <Hero replayRunId={replayRun?.run_id} />

      <Panel
        data-tour="overview-pipeline"
        title="How the pipeline works"
        icon={Layers}
        description="Each step writes its outputs under artifacts/<run_id>/; the figure under each step is read from those files."
      >
        {overview.isError ? (
          <ErrorState compact error={overview.error} onRetry={() => void overview.refetch()} />
        ) : loading ? (
          <SkeletonBlock height={190} />
        ) : (
          <PipelineDiagram nodes={nodes} feedbackLabel="verifier labels feed the next ranking model" />
        )}
      </Panel>

      <section aria-label="Key figures" className="flex flex-col gap-4">
        {overview.isError ? null : (
          <>
            <KpiGrid cols={4} className="xl:grid-cols-2 2xl:grid-cols-4" data-tour="overview-kpis">
              <KpiCard
                label="Inventory"
                icon={Database}
                value={k?.inventory ?? null}
                unit="raw unique sources"
                loading={loading}
                source={pick(paths, "index_stats.json")}
                missing={miss("index_stats")}
                sub={
                  isAvailable(normalised) ? (
                    <>
                      {formatInt(normalised)} unique after normalisation
                    </>
                  ) : (
                    "unique by raw source sha256"
                  )
                }
              />
              <KpiCard
                label="Scan set"
                icon={Filter}
                value={k?.scan_set ?? null}
                unit="sources"
                loading={loading}
                source={pick(paths, "funnel.json")}
                missing={miss("funnel")}
                sub="sampled from the inventory for scanning"
              />
              <KpiCard
                label="Scanned"
                icon={ScanSearch}
                value={k?.scanned ?? null}
                unit="sources"
                loading={loading}
                source={pick(paths, "funnel.json")}
                missing={miss("funnel")}
                sub={isAvailable(k?.scanned) ? `${formatShare(k?.scanned, k?.scan_set)} of the scan set` : undefined}
              />
              <KpiCard
                label="Findings"
                icon={FileCode2}
                value={k?.findings ?? null}
                unit="findings"
                loading={loading}
                source={pick(paths, "funnel.json")}
                missing={miss("funnel")}
                sub="scanner output; unverified candidates"
              />
              <KpiCard
                label="Validated cases"
                icon={ShieldCheck}
                value={isAvailable(k?.validated_cases) ? `${formatInt(k!.validated_cases)} of ${formatInt(k?.cases_total)}` : null}
                unit="cases"
                loading={loading}
                source={pick(paths, "auto_validation.json")}
                missing={miss("case")}
                sub={
                  isAvailable(k?.validated_cases)
                    ? `${formatShare(k?.validated_cases, k?.cases_total)} reviewed or auto-validated${
                        isAvailable(k?.qualifies_now) ? `; ${formatInt(k!.qualifies_now)} meet the auto criteria now` : ""
                      }`
                    : undefined
                }
              />
              <KpiCard
                label="Verifier positives"
                icon={Tag}
                value={k?.verifier_positives ?? null}
                unit="labels"
                loading={loading}
                source={pick(paths, "/labels/")}
                missing={miss("labels")}
                sub={k?.latest_snapshot ? `POSITIVE in label snapshot ${k.latest_snapshot}` : "label snapshot not available"}
              />
              <PromotedCard label="Promoted C1 model" kind="C1" icon={BrainCircuit} p={c1} loading={loading} source={pick(paths, "registry.json")} emphasis />
              <PromotedCard label="Promoted C2 model" kind="C2" icon={Sigma} p={c2} loading={loading} source={pick(paths, "registry.json")} />
            </KpiGrid>
          </>
        )}
      </section>

      <Panel
        title="Recent runs"
        icon={Activity}
        flush
        description="Newest recorded pipeline runs with their per-row outcomes."
        actions={
          <Button asChild variant="ghost" size="sm">
            <Link to="/runs">
              All runs
              <ArrowRight aria-hidden />
            </Link>
          </Button>
        }
      >
        {overview.isError ? (
          <div className="px-6 pb-6">
            <ErrorState compact error={overview.error} onRetry={() => void overview.refetch()} />
          </div>
        ) : loading ? (
          <div className="px-6 pb-6">
            <SkeletonBlock lines={5} />
          </div>
        ) : (
          <RecentRuns runs={overview.data?.recent_runs ?? []} />
        )}
      </Panel>

      <SourcesFootnote response={overview.data} />
    </div>
  );
}

function PromotedCard({
  label,
  kind,
  icon,
  p,
  loading,
  source,
  emphasis,
}: {
  label: string;
  kind: string;
  icon: React.ComponentType<{ className?: string }>;
  p: { model_id: string | null; curated_pr_auc: { mean: number | null; ci95: [number, number] | null } | null } | null;
  loading: boolean;
  source?: string;
  emphasis?: boolean;
}) {
  const mean = p?.curated_pr_auc?.mean ?? null;
  return (
    <KpiCard
      label={label}
      icon={icon}
      value={mean}
      format="score"
      unit="PR-AUC, curated test"
      loading={loading}
      source={source}
      emphasis={emphasis}
      sub={
        <div className="flex min-w-0 flex-col">
          <span className="tabular">
            {emphasis ? (
              <>
                <Term k="pr_auc">PR-AUC</Term> <Term k="family_ci">95% CI</Term>
              </>
            ) : (
              "PR-AUC 95% CI"
            )}{" "}
            {formatInterval(p?.curated_pr_auc?.ci95 ?? null)}</span>
          <span className="truncate font-mono text-xs text-fg-subtle" title={p?.model_id ?? undefined}>
            {p?.model_id ?? `${kind} model id not available`}
          </span>
        </div>
      }
    />
  );
}
