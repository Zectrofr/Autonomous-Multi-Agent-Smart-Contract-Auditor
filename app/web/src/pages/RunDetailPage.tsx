import * as React from "react";
import { AttemptSequenceSummary, EthAmount, Placeholder, ProposalText } from "@/components/run/SequenceParts";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  ArrowLeft,
  BadgeCheck,
  FileJson,
  Download,
  FileText,
  Fingerprint,
  ListOrdered,
  Loader2,
  PlayCircle,
  Printer,
  Rows3,
  ScrollText,
  ShieldCheck,
  Timer,
  TriangleAlert,
} from "lucide-react";
import {
  About,
  DataTable,
  ErrorState,
  HashChip,
  JsonViewer,
  KpiCard,
  Markdown,
  KpiGrid,
  NotAvailable,
  PageHeader,
  Panel,
  SkeletonBlock,
  SourcesFootnote,
  StatusPill,
  Term,
  VerdictBadge,
  VerdictLegend,
  type Column,
  WrapId,
} from "@/components";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { SimpleTooltip } from "@/components/ui/tooltip";
import {
  ApiError,
  useReportMd,
  useRegistry,
  useRun,
  useRunAttempts,
  useVerifyRegistry,
  type RegistryRecord,
  type RunRow,
} from "@/lib/api";
import {
  FindingDetail,
  ManifestViewer,
  PrintHash,
  PrintSummary,
  attemptsForRow,
  isFindingTab,
  usePrintMode,
  type FindingTab,
} from "@/components/run";
import "@/styles/print.css";
import { formatDate, formatInt, formatMs, formatScore, formatShare } from "@/lib/format";
import { VERDICT_LABELS } from "@/lib/verdicts";
import { isObj, normaliseAttempts, normaliseRun, num, str, type AttemptView, type RunStageView, type RunView } from "@/lib/runData";
import { cn } from "@/lib/utils";

type Obj = Record<string, unknown>;

export default function RunDetailPage() {
  const { runId = "" } = useParams<{ runId: string }>();
  const runQ = useRun(runId);
  const run = React.useMemo(() => normaliseRun(runQ.data, runId), [runQ.data, runId]);
  const verify = useVerifyRegistry(runId);
  const [reportOpen, setReportOpen] = React.useState(false);
  usePrintMode();
  // deep-link state: ?finding=<finding_id>&tab=<sequence|source|replays|manifest>&attempt=<attempt_id>
  const [params, setParams] = useSearchParams();
  const nav = React.useMemo<DetailNav>(() => {
    const tab = params.get("tab");
    const update = (patch: Record<string, string | null>) =>
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [k, v] of Object.entries(patch)) {
            if (v === null || v === "") next.delete(k);
            else next.set(k, v);
          }
          return next;
        },
        { replace: true },
      );
    return {
      finding: params.get("finding"),
      tab: isFindingTab(tab) ? tab : null,
      attempt: params.get("attempt"),
      update,
    };
  }, [params, setParams]);

  return (
    <div className="run-print-root">
      <PageHeader
        eyebrow={
          <Link to="/runs" className="inline-flex items-center gap-1 hover:underline">
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> Runs
          </Link>
        }
        title={runId}
        subtitle={runId}
        description={
          <>
            Stages, ranked <Term k="finding">findings</Term> and outcomes, attempts,{" "}
            <Term k="evidence_manifest">evidence manifests</Term> and <Term k="registry_record">registry records</Term> for
            this run.
          </>
        }
        actions={
          <div className="print-hide flex flex-wrap items-center gap-2">
            <Button variant="outline" onClick={() => window.print()} disabled={!run}>
              <Printer aria-hidden /> Print
            </Button>
            <Button variant="outline" asChild>
              <Link to={`/audit?replay=${encodeURIComponent(runId)}`}>
                <PlayCircle aria-hidden /> Replay in Audit
              </Link>
            </Button>
            <Button variant="outline" asChild>
              <a href={`/api/runs/${encodeURIComponent(runId)}/evidence.zip`} download data-tour="download-evidence">
                <Download aria-hidden /> Download evidence
              </a>
            </Button>
            <Button variant="secondary" onClick={() => setReportOpen(true)} disabled={!run}>
              <FileText aria-hidden /> Open report
            </Button>
            <Button
              onClick={() => {
                verify.mutate();
                // the result is shown in the Registry records panel: take the user there
                scrollToId("registry-records");
              }}
              disabled={verify.isPending || !run}
              data-tour="verify-registry"
            >
              {verify.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <ShieldCheck aria-hidden />}
              {verify.isPending ? "Verifying registry" : "Verify registry"}
            </Button>
            {verify.data ? (
              <button
                type="button"
                role="status"
                data-testid="verify-header-result"
                onClick={() => scrollToId("registry-records")}
                className={cn(
                  "rounded-md border px-2 py-1 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                  verify.data.ok === true ? "border-accent/50 text-accent" : "border-dashed border-unknown/70 text-unknown-fg",
                )}
              >
                {verify.data.ok === true
                  ? `Passed (${formatInt(Array.isArray(verify.data.records) ? verify.data.records.length : null)} record${Array.isArray(verify.data.records) && verify.data.records.length === 1 ? "" : "s"}), see below`
                  : verify.data.ok === false
                    ? "Did not pass, see below"
                    : "No result (unknown), see below"}
              </button>
            ) : verify.isError ? (
              <span role="status" className="text-sm text-unknown-fg">Verification request failed: outcome unknown</span>
            ) : null}
          </div>
        }
      />
      {runQ.isPending ? (
        <div className="flex flex-col gap-6">
          <KpiGrid cols={4}>
            {Array.from({ length: 4 }).map((_, i) => (
              <KpiCard key={i} label="Loading" value={null} loading />
            ))}
          </KpiGrid>
          <SkeletonBlock height={280} />
          <SkeletonBlock height={360} />
        </div>
      ) : runQ.isError ? (
        <ErrorState title={`Could not load run ${runId}`} error={runQ.error} onRetry={() => void runQ.refetch()} />
      ) : !run ? (
        <ErrorState title={`Run ${runId} returned no report`} />
      ) : (
        <RunContent run={run} verify={verify} nav={nav} />
      )}
      {run ? <ReportDialog run={run} open={reportOpen} onOpenChange={setReportOpen} /> : null}
    </div>
  );
}

interface DetailNav {
  finding: string | null;
  tab: FindingTab | null;
  attempt: string | null;
  update: (patch: Record<string, string | null>) => void;
}

function scrollToId(id: string) {
  // after the next paint, so a newly opened panel exists
  requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" }));
}

type VerifyMutation = ReturnType<typeof useVerifyRegistry>;

function RunContent({ run, verify, nav }: { run: RunView; verify: VerifyMutation; nav: DetailNav }) {
  const r = run.report;
  const rows = run.rows;
  const stageTotal = run.stages.reduce((a, s) => a + (num(s.ms) ?? 0), 0);
  const jobs = isObj(r.jobs) ? (r.jobs as Obj) : null;
  const res = jobs && isObj(jobs.resources) ? (jobs.resources as Obj) : null;
  const counts: Record<string, number> = {};
  for (const row of rows) {
    const v = row.outcome?.verdict ?? "no_verdict";
    counts[v] = (counts[v] ?? 0) + 1;
  }
  const confirmed = counts.CONFIRMED ?? 0;

  return (
    <div className="flex flex-col gap-6">
      <KpiGrid cols={4}>
        <KpiCard
          label="Findings ranked"
          value={rows.length}
          unit="findings"
          sub={
            <>
              <Term k="top_k">Top-k</Term> {num(r.top_k) ?? "not available"}
            </>
          }
        />
        <KpiCard
          label="Confirmed"
          value={confirmed}
          unit={`of ${formatInt(rows.length)}`}
          emphasis={confirmed > 0}
          sub={
            <span className="tabular">
              {formatInt(counts.UNCONFIRMED ?? 0)} {VERDICT_LABELS.UNCONFIRMED.toLowerCase()} · {formatInt(counts.no_verdict ?? 0)} {VERDICT_LABELS.none.toLowerCase()}
            </span>
          }
        />
        <KpiCard
          label="Stage time"
          value={stageTotal || null}
          format="ms"
          sub={res ? `Agent wall time ${formatMs(num(res.wall_time_ms))}, verifier ${formatMs(num(res.verifier_ms))}` : undefined}
        />
        <KpiCard
          label="Model calls"
          value={res ? num(res.llm_calls) : null}
          unit="calls"
          sub={
            res
              ? `${formatInt(num(res.prompt_tokens))} prompt / ${formatInt(num(res.completion_tokens))} completion tokens`
              : undefined
          }
        />
      </KpiGrid>

      <ContextPanel run={run} />
      <StagesPanel run={run} total={stageTotal} />
      <FindingsPanel
        run={run}
        selected={nav.finding}
        onSelect={(id) => {
          nav.update({ finding: id, tab: null, attempt: null });
          scrollToId("finding-detail");
        }}
      />
      {nav.finding ? (
        <FindingDetail
          runId={run.runId}
          findingId={nav.finding}
          row={rows.find((r) => r.finding_id === nav.finding)}
          tab={nav.tab}
          onTab={(t) => nav.update({ tab: t })}
          attemptId={nav.attempt}
          onAttempt={(id) => nav.update({ attempt: id })}
          onClose={() => nav.update({ finding: null, tab: null, attempt: null })}
        />
      ) : null}
      <AttemptsPanel run={run} nav={nav} />
      <RegistryPanel runId={run.runId} verify={verify} />
      <PrintSummary runId={run.runId} rows={rows} />
    </div>
  );
}

/* ------------------------------------------------------------------ */

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <dt className="eyebrow">{label}</dt>
      <dd className="min-w-0 text-sm text-fg">{children}</dd>
    </div>
  );
}

function ContextPanel({ run }: { run: RunView }) {
  const r = run.report;
  const contract = isObj(r.contract) ? (r.contract as Obj) : {};
  const provider = isObj(r.provider) ? (r.provider as Obj) : null;
  const ranker = isObj(r.ranker) ? (r.ranker as Obj) : null;
  const targets = Array.isArray(contract.matching_targets) ? contract.matching_targets.filter(isObj) : [];
  return (
    <Panel title="Run context" icon={Fingerprint} footer={<SourcesFootnote sources={run.sources.filter((s): s is string => typeof s === "string")} missing={run.missing} />}>
      <dl className="grid grid-cols-1 gap-x-8 gap-y-4 xl:grid-cols-3">
        <Field label="Contract">
          <span className="block text-[length:calc(13px+var(--fs-bump))]">{str(contract.path) ? <WrapId value={str(contract.path)!} coarse /> : "not available"}</span>
          <span className="mt-1 block">
            <PrintHash value={str(contract.source_id) ?? str(contract.sha256)} label="source" head={8} tail={6} />
          </span>
        </Field>
        <Field label="Compiler">
          <span className="font-mono">{str(contract.solc) ?? "not available"}</span>
          {str(contract.solc_from) ? (
            <span className="ml-2 text-fg-subtle" title={`recorded as: ${str(contract.solc_from)}`}>
              {str(contract.solc_from)!.startsWith("recipe pin")
                ? "· pinned by the case recipe (matched by source sha256)"
                : str(contract.solc_from) === "default"
                  ? "· pipeline default"
                  : `· ${str(contract.solc_from)}`}
            </span>
          ) : null}
        </Field>
        <Field label="Written">{formatDate(str(r.written_at))}</Field>
        <Field label="Model provider">
          {provider ? (
            <div className="flex flex-col gap-1">
              <span className="font-mono">
                {str(provider.provider) ?? "?"} / {str(provider.model_id) ?? "?"}
              </span>
              <PrintHash value={str(provider.model_version)} label="version" head={8} tail={6} />
            </div>
          ) : typeof r.provider === "string" ? (
            <span className="font-mono">{r.provider}</span>
          ) : (
            <NotAvailable />
          )}
        </Field>
        <Field label="Ranker">
          {ranker ? (
            <div className="flex flex-col gap-1">
              <span className="text-[length:calc(13px+var(--fs-bump))]">
                <WrapId value={`${str(ranker.kind)}: ${str(ranker.model_id) ?? "not available"}`} coarse />
              </span>
              <PrintHash value={str(ranker.model_sha256)} label="model" head={8} tail={6} />
              {str(ranker.note) ? <span className="text-xs text-fg-subtle">{str(ranker.note)}</span> : null}
            </div>
          ) : typeof r.ranker === "string" ? (
            <span className="font-mono">{r.ranker}</span>
          ) : (
            <NotAvailable />
          )}
        </Field>
        <Field label="Approved targets for this source">
          {targets.length ? (
            <ul className="flex flex-col gap-1">
              {targets.map((t, i) => (
                <li key={i} className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-[length:calc(13px+var(--fs-bump))]">{str(t.case_id)}</span>
                  <StatusPill
                    status={t.reviewed === true ? "ok" : str(t.review_status)}
                    label={str(t.review_status) ?? "unknown"}
                    tone={t.reviewed === true ? "accent" : "unknown"}
                  />
                </li>
              ))}
            </ul>
          ) : (
            <span className="text-fg-subtle">none recorded</span>
          )}
        </Field>
      </dl>
      {str(r.disclaimer) ? (
        <About label="About these results" className="mt-5">
          <p>{str(r.disclaimer)}</p>
        </About>
      ) : null}
    </Panel>
  );
}

/* ------------------------------------------------------------------ */

function detailText(d: unknown): string | null {
  if (!isObj(d)) return null;
  const parts = Object.entries(d)
    .filter(([, v]) => v !== null && typeof v !== "object")
    .map(([k, v]) => `${k.replace(/_/g, " ")}: ${String(v)}`);
  return parts.length ? parts.join(", ") : null;
}

function StagesPanel({ run, total }: { run: RunView; total: number }) {
  const max = Math.max(0, ...run.stages.map((s) => num(s.ms) ?? 0));
  const columns: Column<RunStageView>[] = [
    { id: "stage", header: "Stage", accessor: (s) => s.stage, cell: (s) => <span className="font-medium text-fg">{s.stage}</span> },
    { id: "status", header: "Status", accessor: (s) => s.status, cell: (s) => <StatusPill status={s.status} /> },
    {
      id: "start",
      header: "Started at",
      accessor: (s) => num(s.offset_ms),
      cell: (s) => (
        <div className="flex flex-col whitespace-nowrap">
          <span className="tabular">{num(s.offset_ms) !== null ? `+${formatMs(num(s.offset_ms))}` : "not available"}</span>
          <span className="text-xs text-fg-subtle">{formatDate(s.started_at)}</span>
        </div>
      ),
    },
    {
      id: "ms",
      header: "Duration",
      align: "right",
      accessor: (s) => num(s.ms),
      cell: (s) => <span className="tabular whitespace-nowrap">{formatMs(num(s.ms))}</span>,
    },
    {
      id: "share",
      header: "Share of stage time",
      sortable: false,
      width: "26%",
      cell: (s) => {
        const ms = num(s.ms);
        return ms === null ? (
          <NotAvailable />
        ) : (
          <div className="flex items-center gap-3">
            <div className="h-2 min-w-[80px] flex-1 rounded-full bg-surface-2" aria-hidden>
              <div className="h-full rounded-full bg-accent" style={{ width: `${max > 0 ? Math.max(0.5, (ms / max) * 100) : 0}%` }} />
            </div>
            <span className="tabular w-14 text-right text-xs text-fg-subtle">{formatShare(ms, total)}</span>
          </div>
        );
      },
    },
    {
      id: "note",
      header: "Note",
      sortable: false,
      cell: (s) => {
        const text = [s.note, s.error ? `error: ${s.error}` : null, detailText(s.detail)].filter(Boolean).join(" · ");
        return text ? <span className={cn("block max-w-[420px] text-sm", s.error ? "text-unknown-fg" : "text-fg-muted")}>{text}</span> : null;
      },
    },
  ];
  return (
    <Panel title="Stages" icon={Timer} description="Pipeline stages in run order, with recorded durations.">
      <DataTable rows={run.stages} columns={columns} getRowId={(s, i) => `${s.stage}-${i}`} dense caption="Pipeline stages" />
    </Panel>
  );
}

/* ------------------------------------------------------------------ */

function FindingsPanel({
  run,
  selected,
  onSelect,
}: {
  run: RunView;
  selected: string | null;
  onSelect: (findingId: string) => void;
}) {
  const columns: Column<RunRow>[] = [
    { id: "rank", header: "Rank", align: "right", accessor: (r) => r.rank, mono: true },
    {
      id: "finding",
      header: "Finding",
      accessor: (r) => r.finding_id,
      cell: (r) => (
        <div className="flex min-w-[160px] max-w-[240px] flex-col gap-0.5 2xl:max-w-[300px]">
          <span className="text-[length:calc(13px+var(--fs-bump))] text-fg"><WrapId value={r.finding_id} coarse /></span>
          <span className="text-xs text-fg-subtle">
            {r.category ?? "no category"} · {r.scanner ?? "no scanner"}
            {r.check && r.check !== r.category ? ` · ${r.check}` : ""}
          </span>
        </div>
      ),
    },
    {
      id: "score",
      header: "Ranking score",
      title: "Ranking prediction from the ranker; not a verdict",
      align: "right",
      accessor: (r) => r.score,
      cell: (r) => <span className="tabular text-fg-muted">{formatScore(r.score)}</span>,
    },
    {
      id: "test",
      header: "Test status",
      narrowDetail: true,
      accessor: (r) => r.test_status,
      cell: (r) => (
        <div className="flex min-w-[180px] max-w-[260px] flex-col gap-0.5 text-sm 2xl:max-w-[360px]">
          <span className="text-fg-muted">{r.test_status ?? "not available"}</span>
        </div>
      ),
    },
    {
      id: "outcome",
      header: "Outcome",
      accessor: (r) => r.outcome?.verdict ?? null,
      cell: (r) => (
        <div className="flex flex-col items-start gap-1">
          <VerdictBadge
            verdict={r.outcome?.verdict}
            execution_status={r.outcome?.execution_status}
            reason_code={r.outcome?.reason_code}
            testStatus={r.test_status}
            size="sm"
          />
          {typeof r.tries === "number" ? (
            <span className="tabular text-xs text-fg-subtle">
              {formatInt(r.tries)} {r.tries === 1 ? "try" : "tries"}
            </span>
          ) : null}
        </div>
      ),
    },
  ];
  return (
    <Panel
      data-tour="run-findings"
      title="Ranked findings and outcomes"
      icon={ListOrdered}
      className="print:hidden"
      description={
        <>
          The <Term k="model_score">ranking score</Term> orders findings for testing; it is a prediction, never a verdict.
          Click a finding to open its detail: source lines, <Term k="check_sequence">check sequence</Term>, replays and
          evidence manifest.
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <DataTable
          rows={run.rows}
          columns={columns}
          getRowId={(r) => r.finding_id}
          detailLabel="Show recipe, case and note"
          renderDetail={(r) => (
            <dl className="grid grid-cols-[auto_1fr] items-center gap-x-6 gap-y-1.5 text-sm">
              <dt className="text-fg-subtle">Recipe / case</dt>
              <dd className="flex flex-wrap items-center gap-2">
                {r.case_id ? (
                  <>
                    <span className="font-mono text-[length:calc(13px+var(--fs-bump))]">{r.case_id}</span>
                    {r.review_status ? (
                      <StatusPill
                        status={r.review_status === "UNREVIEWED" ? "UNREVIEWED" : "ok"}
                        label={r.review_status}
                        tone={r.review_status === "UNREVIEWED" ? "unknown" : "accent"}
                      />
                    ) : null}
                  </>
                ) : (
                  <span className="text-fg-subtle">{r.recipe_kind ?? "none"}</span>
                )}
              </dd>
              {typeof r.note === "string" ? (
                <>
                  <dt className="text-fg-subtle">Note</dt>
                  <dd className="measure text-fg-muted">{r.note}</dd>
                </>
              ) : null}
            </dl>
          )}
          initialSort={{ id: "rank", dir: "asc" }}
          onRowClick={(r) => onSelect(r.finding_id)}
          selectedId={selected}
          caption="Ranked findings"
          empty={<NotAvailable label="no findings in this report" />}
        />
        <VerdictLegend compact />
      </div>
    </Panel>
  );
}

/* ------------------------------------------------------------------ */

function StepsTable({ steps }: { steps: unknown[] }) {
  if (!steps.length) return <span className="text-sm text-fg-subtle">No check sequence recorded.</span>;
  return (
    <div className="overflow-x-auto rounded-md border border-border">
      <table className="w-full min-w-[560px] text-sm">
        <thead className="bg-surface-2">
          <tr className="text-left">
            <th className="eyebrow px-3 py-2">#</th>
            <th className="eyebrow px-3 py-2">Operation</th>
            <th className="eyebrow px-3 py-2">Target</th>
            <th className="eyebrow px-3 py-2">Function / contract</th>
            <th className="eyebrow px-3 py-2">Args</th>
            <th className="eyebrow px-3 py-2 text-right">Value</th>
          </tr>
        </thead>
        <tbody>
          {steps.map((s, i) => {
            const o = isObj(s) ? s : {};
            return (
              <tr key={i} className="border-t border-border/60 font-mono text-[length:calc(13px+var(--fs-bump))]">
                <td className="px-3 py-1.5 text-fg-subtle">{i + 1}</td>
                <td className="px-3 py-1.5 text-accent">{str(o.op) ?? "?"}</td>
                <td className="px-3 py-1.5">{str(o.to) ? <Placeholder v={str(o.to)!} /> : str(o.source) ?? ""}</td>
                <td className="px-3 py-1.5">{str(o.function) ?? str(o.contract) ?? ""}</td>
                <td className="max-w-[260px] break-all px-3 py-1.5 text-fg-muted">
                  {Array.isArray(o.args)
                    ? o.args.map((a, j) => (
                        <span key={j}>
                          {typeof a === "string" && a.startsWith("$") ? <Placeholder v={a} /> : typeof a === "string" ? a : JSON.stringify(a)}
                          {j < (o.args as unknown[]).length - 1 ? ", " : ""}
                        </span>
                      ))
                    : ""}
                </td>
                <td className="px-3 py-1.5 text-right font-sans">
                  {o.value_wei !== undefined && o.value_wei !== null ? <EthAmount wei={o.value_wei} /> : ""}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function AttemptCard({
  runId,
  a,
  selected,
  findingId,
  onShowManifest,
  onOpenFinding,
}: {
  runId: string;
  a: AttemptView;
  selected: boolean;
  findingId: string | null;
  onShowManifest: () => void;
  onOpenFinding: () => void;
}) {
  const steps = Array.isArray(a.proposal_steps) ? a.proposal_steps : [];
  return (
    <article
      className={cn(
        "flex flex-col gap-3 rounded-md border bg-surface-2/30 p-4 break-inside-avoid",
        selected ? "border-accent/60 shadow-[inset_3px_0_0_0_rgb(var(--accent))]" : "border-border",
      )}
    >
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <VerdictBadge verdict={a.verdict} execution_status={a.execution_status} reason_code={a.reason_code} />
            <span className="break-all font-mono text-sm text-fg">{a.attempt_id ?? "no attempt id"}</span>
          </div>
          <span className="text-xs text-fg-subtle">
            job <span className="font-mono">{a.job_id}</span> · try {a.try ?? "?"} · {a.execution_status ?? "status not recorded"} /{" "}
            <span className="font-mono">{a.reason_code ?? "reason code not recorded"}</span>
          </span>
        </div>
        <div className="print-hide flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={onOpenFinding} disabled={!findingId}>
            <ListOrdered aria-hidden /> Finding detail
          </Button>
          <Button variant="outline" size="sm" onClick={onShowManifest} disabled={!a.attempt_id || a.has_manifest === false}>
            <FileJson aria-hidden /> {selected ? "Manifest shown below" : "Show manifest"}
          </Button>
        </div>
      </header>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-3 xl:grid-cols-4">
        <Field label="Verifier time">{formatMs(num(a.verifier_ms) ?? num(a.ms))}</Field>
        <Field label="Tokens">
          <span className="tabular">
            {formatInt(num(a.prompt_tokens))} prompt / {formatInt(num(a.completion_tokens))} completion
          </span>
        </Field>
        <Field label="Oracle">
          {a.oracle_id ? (
            <SimpleTooltip content={<code className="break-all font-mono text-xs">{a.oracle_id}</code>}>
              <span tabIndex={0} className="block break-all font-mono text-[length:calc(13px+var(--fs-bump))]">
                <span className="print:hidden">{a.property_id ?? a.oracle_id.split("@")[0]}</span>
                <span className="hidden print:inline">{a.oracle_id}</span>
              </span>
            </SimpleTooltip>
          ) : (
            <NotAvailable label="not recorded" />
          )}
        </Field>
        <Field label="Manifest">
          <PrintHash value={a.manifest_sha256 ?? null} missingLabel="not recorded" />
        </Field>
      </dl>
      <div className="flex flex-col gap-2">
        <span className="eyebrow">Check sequence</span>
        <AttemptSequenceSummary runId={runId} attemptId={a.attempt_id} hasManifest={a.has_manifest} steps={steps} />
        <ProposalText text={a.proposal_description} author={a.proposal_author} />
        <StepsTable steps={steps} />
      </div>
      {a.feedback ? (
        <details className="text-sm">
          <summary className="cursor-pointer text-fg-subtle hover:text-fg">Verifier feedback</summary>
          <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words rounded-sm bg-surface-2 px-3 py-2 font-mono text-xs text-fg-muted">
            {a.feedback}
          </pre>
        </details>
      ) : null}
    </article>
  );
}

function AttemptsPanel({ run, nav }: { run: RunView; nav: DetailNav }) {
  const runId = run.runId;
  const q = useRunAttempts(runId);
  const attempts = React.useMemo(() => normaliseAttempts(q.data), [q.data]);
  // finding of each attempt, joined by job_id from the report rows
  const findingOf = React.useCallback(
    (a: AttemptView) => run.rows.find((r) => attemptsForRow(r, [a]).length > 0)?.finding_id ?? null,
    [run.rows],
  );
  const findingRow = nav.finding ? run.rows.find((r) => r.finding_id === nav.finding) : undefined;
  const findingAttempts = attemptsForRow(findingRow, attempts);
  const usable = (a: AttemptView | undefined) => (a && a.attempt_id && a.has_manifest !== false ? a : undefined);
  const shown =
    usable(attempts.find((a) => a.attempt_id === nav.attempt)) ??
    usable(findingAttempts.find((a) => a.attempt_id === findingRow?.outcome?.attempt_id)) ??
    usable(findingAttempts[findingAttempts.length - 1]) ??
    attempts.find((a) => usable(a));
  return (
    <>
      <Panel
        id="attempts"
        title="Attempts"
        icon={Rows3}
        description="Each try of the agent: the proposed check sequence, the verifier outcome and its evidence manifest."
        footer={<SourcesFootnote response={q.data as Obj | undefined} />}
      >
        {q.isPending ? (
          <SkeletonBlock height={220} />
        ) : q.isError ? (
          <ErrorState compact title="Could not load attempts" error={q.error} onRetry={() => void q.refetch()} />
        ) : attempts.length === 0 ? (
          <p className="measure text-base text-fg-muted">No attempts were recorded for this run. Findings without attempts carry no verdict.</p>
        ) : (
          <div className="flex flex-col gap-4">
            {attempts.map((a, i) => {
              const fid = findingOf(a);
              return (
                <AttemptCard
                  key={a.attempt_id ?? `${a.job_id}-${i}`}
                  runId={runId}
                  a={a}
                  selected={!!a.attempt_id && a.attempt_id === shown?.attempt_id}
                  findingId={fid}
                  onShowManifest={() => {
                    nav.update({ attempt: a.attempt_id });
                    scrollToId("evidence-manifest");
                  }}
                  onOpenFinding={() => {
                    if (!fid) return;
                    nav.update({ finding: fid, attempt: a.attempt_id, tab: "sequence" });
                    scrollToId("finding-detail");
                  }}
                />
              );
            })}
          </div>
        )}
      </Panel>
      <Panel
        id="evidence-manifest"
        title="Evidence manifest"
        icon={ScrollText}
        description="The manifest the verifier wrote for one attempt. Digests have a copy button. Validate manifest re-runs the independent check (read-only) and shows its result here."
      >
        {q.isPending ? (
          <SkeletonBlock height={240} />
        ) : q.isError ? (
          <ErrorState compact title="Could not load attempts" error={q.error} onRetry={() => void q.refetch()} />
        ) : !shown ? (
          <p className="text-base text-fg-muted">No attempt with a manifest in this run.</p>
        ) : (
          <ManifestViewer
            key={shown.attempt_id}
            runId={runId}
            attemptId={shown.attempt_id}
            manifestSha256={shown.manifest_sha256}
            hasManifest={shown.has_manifest}
          />
        )}
      </Panel>
    </>
  );
}

/* ------------------------------------------------------------------ */

function BoolCell({ v, yes, no }: { v: unknown; yes: string; no: string }) {
  if (v === true) return <StatusPill status="ok" label={yes} tone="accent" />;
  if (v === false) return <StatusPill status="failed" label={no} tone="unknown" />;
  return <NotAvailable />;
}

function RegistryPanel({ runId, verify }: { runId: string; verify: VerifyMutation }) {
  const q = useRegistry(runId);
  const records: RegistryRecord[] = Array.isArray(q.data?.records) ? q.data!.records! : [];
  const [elapsed, setElapsed] = React.useState(0);
  React.useEffect(() => {
    if (!verify.isPending) return;
    setElapsed(0);
    const t0 = Date.now();
    const id = setInterval(() => setElapsed(Date.now() - t0), 500);
    return () => clearInterval(id);
  }, [verify.isPending]);

  const columns: Column<RegistryRecord>[] = [
    { id: "id", header: "Record", accessor: (r) => (typeof r.record_id === "number" ? r.record_id : String(r.record_id)), mono: true },
    {
      id: "finding",
      header: "Finding",
      accessor: (r) => str(r.finding_id),
      cell: (r) => <span className="block min-w-[180px] max-w-[260px] text-[length:calc(13px+var(--fs-bump))]">{str(r.finding_id) ? <WrapId value={str(r.finding_id)!} coarse /> : "not available"}</span>,
    },
    { id: "block", header: "Block", align: "right", accessor: (r) => r.block, mono: true },
    {
      id: "checks",
      header: "Recorded checks",
      sortable: false,
      cell: (r) => (
        <div className="flex flex-col items-start gap-1 whitespace-nowrap text-xs">
          <span className="flex items-center gap-1.5">
            <span className="w-14 text-fg-subtle">record</span>
            <BoolCell v={r.ok} yes="ok" no="failed" />
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-14 text-fg-subtle">bundle</span>
            <BoolCell v={r.bundle_valid} yes="valid" no="invalid" />
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-14 text-fg-subtle">revoked</span>
            {r.revoked === true ? (
              <StatusPill status="revoked" label="revoked" tone="unknown" />
            ) : r.revoked === false ? (
              <span className="text-fg-muted">no</span>
            ) : (
              <NotAvailable />
            )}
          </span>
        </div>
      ),
    },
  ];

  // The result of this session's check, else the last console check saved in report/registry-verify.json.
  const saved = isObj(q.data?.console_verify) ? (q.data!.console_verify as Obj) : undefined;
  const result = (verify.data as (Obj & { ok?: boolean | null }) | undefined) ?? (saved as (Obj & { ok?: boolean | null }) | undefined);
  const ok = result?.ok;
  const problems = result && Array.isArray(result.problems) ? (result.problems as unknown[]) : [];

  return (
    <Panel
      id="registry-records"
      title="Registry records"
      icon={ShieldCheck}
      description="Commitments written to the evidence registry for confirmed findings, and the last recorded verification."
      actions={
        <Button size="sm" onClick={() => verify.mutate()} disabled={verify.isPending} className="print-hide">
          {verify.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <ShieldCheck aria-hidden />}
          {verify.isPending ? "Verifying" : "Verify registry"}
        </Button>
      }
      footer={<SourcesFootnote response={q.data} />}
    >
      <div className="flex flex-col gap-4">
        {verify.isPending ? (
          <div className="flex items-center gap-3 rounded-md border border-accent/40 bg-accent/5 px-4 py-3 text-sm text-fg" role="status">
            <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden />
            Running the registry verification for this run ({formatMs(elapsed)} elapsed; it usually takes about 20 s).
          </div>
        ) : verify.isError ? (
          <div className="rounded-md border border-dashed border-unknown/60 bg-unknown/5 px-4 py-3 text-sm text-unknown-fg" role="alert">
            The verification request failed; the registry state is unknown. {verify.error.message}
          </div>
        ) : result ? (
          <div
            className={cn(
              "flex flex-col gap-2 rounded-md border px-4 py-3 text-sm",
              ok === true ? "border-accent/40 bg-accent/5" : "border-dashed border-unknown/60 bg-unknown/5",
            )}
            role="status"
          >
            <div className="flex flex-wrap items-center gap-2">
              {ok === true ? (
                <BadgeCheck className="h-4 w-4 text-accent" aria-hidden />
              ) : (
                <TriangleAlert className="h-4 w-4 text-unknown-fg" aria-hidden />
              )}
              <span className={cn("font-semibold", ok === true ? "text-accent" : "text-unknown-fg")}>
                {ok === true
                  ? "Registry verification passed"
                  : ok === false
                    ? "Registry verification reported problems"
                    : "No verification result (unknown)"}
              </span>
              {typeof result.status === "string" ? <span className="text-xs text-fg-subtle">status {result.status}</span> : null}
              {typeof result.exit_code === "number" ? <span className="text-xs text-fg-subtle">exit code {result.exit_code}</span> : null}
              {Array.isArray(result.records) ? (
                <span className="text-xs text-fg-subtle">{formatInt(result.records.length)} {result.records.length === 1 ? "record" : "records"} checked</span>
              ) : null}
              {typeof result.verified_at === "string" ? (
                <span className="text-xs text-fg-subtle">checked {formatDate(result.verified_at)}</span>
              ) : null}
            </div>
            <span className="text-xs text-fg-muted">
              Saved to <code className="font-mono">report/registry-verify.json</code>; the run's recorded report/verification.json is
              left unchanged.
            </span>
            {typeof result.command === "string" ? <code className="break-all text-xs text-fg-subtle">{result.command}</code> : null}
            {problems.length ? (
              <ul className="list-disc pl-5 text-fg-muted">
                {problems.map((p, i) => (
                  <li key={i}>{typeof p === "string" ? p : JSON.stringify(p)}</li>
                ))}
              </ul>
            ) : null}
            {typeof result.output === "string" && result.output ? (
              <details>
                <summary className="cursor-pointer text-fg-subtle hover:text-fg">Command output</summary>
                <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap break-all rounded-sm bg-surface-2 px-3 py-2 font-mono text-xs text-fg-muted">
                  {result.output}
                </pre>
              </details>
            ) : null}
          </div>
        ) : null}

        {q.isPending ? (
          <SkeletonBlock height={120} />
        ) : q.isError ? (
          <ErrorState compact title="Could not load registry records" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <div className="flex flex-col gap-4 print:hidden">
            <DataTable
              rows={records}
              columns={columns}
              getRowId={(r) => String(r.record_id)}
              detailLabel="Show report hash, manifest sha256 and transaction"
              renderDetail={(r) => (
                <div className="grid grid-cols-[72px_auto] items-center justify-start gap-x-2 gap-y-1 text-xs">
                  <span className="text-fg-subtle">report</span>
                  <HashChip value={r.report_hash} head={12} tail={8} />
                  <span className="text-fg-subtle">manifest</span>
                  <HashChip value={r.manifest_sha256} head={12} tail={8} />
                  <span className="text-fg-subtle">transaction</span>
                  <HashChip value={r.tx} head={12} tail={8} />
                </div>
              )}
              caption="Registry records"
              empty={
                <p className="measure text-base text-fg-muted">
                  No registry records for this run. Records are written only for confirmed findings.
                </p>
              }
            />
            {q.data && (q.data.verification !== undefined || q.data.commitments !== undefined) ? (
              <details className="text-sm">
                <summary className="cursor-pointer text-fg-subtle hover:text-fg">Raw commitments and verification files</summary>
                <div className="mt-2 grid grid-cols-1 gap-4 2xl:grid-cols-2">
                  <JsonViewer data={q.data.commitments ?? null} rootLabel="commitments" expandDepth={1} maxHeight={360} />
                  <JsonViewer data={q.data.verification ?? null} rootLabel="verification" expandDepth={2} maxHeight={360} />
                </div>
              </details>
            ) : null}
          </div>
        )}
      </div>
    </Panel>
  );
}

/* ------------------------------------------------------------------ */

function ReportDialog({ run, open, onOpenChange }: { run: RunView; open: boolean; onOpenChange: (o: boolean) => void }) {
  const r = run.report;
  const md = useReportMd(open ? run.runId : undefined);
  const missingMd = md.error instanceof ApiError && md.error.status === 404;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-5xl">
        <DialogHeader>
          <DialogTitle>Run report: {run.runId}</DialogTitle>
          <DialogDescription>
            The run's report.md as written by the pipeline (<code className="break-all font-mono text-xs">artifacts/{run.runId}/report.md</code>).
          </DialogDescription>
        </DialogHeader>
        {md.isPending ? (
          <SkeletonBlock lines={10} />
        ) : missingMd ? (
          <p className="rounded-md border border-dashed border-unknown/60 bg-unknown/5 px-4 py-3 text-sm text-unknown-fg">
            report.md is not available for this run. The report.json view below is what the run wrote.
          </p>
        ) : md.isError ? (
          <ErrorState compact title="Could not load report.md" error={md.error} onRetry={() => void md.refetch()} />
        ) : (
          <Markdown source={md.data ?? ""} wrapTables />
        )}
        <details className="text-sm" open={missingMd}>
          <summary className="cursor-pointer text-fg-subtle hover:text-fg">report.json</summary>
          <div className="mt-2">
            <JsonViewer data={r} rootLabel="report.json" expandDepth={1} maxHeight={420} />
          </div>
        </details>
      </DialogContent>
    </Dialog>
  );
}
