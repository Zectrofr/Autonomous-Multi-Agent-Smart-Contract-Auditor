/**
 * Outcome of one recorded run: verdict headline, findings table, source with the selected
 * finding highlighted, evidence manifest (with independent validation) and registry record
 * (with registry verification). Every value comes from /api/runs/{id}/...
 */
import * as React from "react";
import { Link } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  CircleDashed,
  FileCheck2,
  FileCode2,
  FileJson,
  ListOrdered,
  Loader2,
  Minus,
  ShieldCheck,
  Stamp,
  TriangleAlert,
} from "lucide-react";
import {
  About,
  CodeViewer,
  DataTable,
  EmptyState,
  ErrorState,
  HashChip,
  JsonViewer,
  NotAvailable,
  Panel,
  SkeletonBlock,
  SourcesFootnote,
  VerdictBadge,
  Term,
  VerdictLegend,
  type Column,
  WrapId,
} from "@/components";
import { Button } from "@/components/ui/button";
import {
  useManifest,
  useRegistry,
  useRun,
  useRunAttempts,
  useRunSource,
  useValidateManifest,
  useVerifyRegistry,
  type RegistryRecord,
  type RunRow,
} from "@/lib/api";
import { formatDate, formatInt, formatMs, formatScore } from "@/lib/format";
import { VERDICT_LABELS } from "@/lib/verdicts";
import { attemptsOf, findingLines, registryRecordsOf, runDetailOf, runHeadline, scanOutcome, testStatusGroup, type Headline } from "@/lib/run";
import { cn } from "@/lib/utils";
import { ResultMeaning } from "@/components/audit/ResultMeaning";

/* ------------------------------------------------------------------ */
/* Verdict headline                                                    */
/* ------------------------------------------------------------------ */

function headlineText(h: Headline, scan: ReturnType<typeof scanOutcome>): { title: string; sub: string } {
  if (h.total === 0 && (scan?.kind === "failed" || scan?.kind === "timeout"))
    return {
      title: "Scan did not finish: outcome unknown",
      sub: `${scan.kind === "timeout" ? "The scanner timed out" : "The contract did not compile or the scanner failed"}${
        scan.error ? ` (${scan.error.slice(0, 160)})` : ""
      }. No finding was produced, ranked or tested, so nothing is known about this contract. This is not a negative result.`,
    };
  if (h.total === 0)
    return {
      title: "No findings from the scanner",
      sub: "The scanner reported no findings, so nothing was ranked or tested. This is not a safety claim: the scanner's rules do not cover every defect.",
    };
  if (h.kind === "confirmed")
    return {
      title: `${VERDICT_LABELS.CONFIRMED}: property violation replayed`,
      sub: `${formatInt(h.count)} of ${formatInt(h.total)} ranked findings confirmed by the independent oracle and fresh replays.`,
    };
  if (h.kind === "no-violation")
    return {
      title: `${VERDICT_LABELS.UNCONFIRMED} within the budget`,
      sub: `${formatInt(h.tested)} of ${formatInt(h.total)} ranked findings were tested. This is not a safety claim; untested findings stay unknown.`,
    };
  return {
    title: VERDICT_LABELS.none,
    sub: `None of the ${formatInt(h.total)} ranked findings reached a verdict. Unknown is not negative and not safe.`,
  };
}

function VerdictCard({
  rows,
  meta,
  exitCode,
  scan,
}: {
  rows: RunRow[];
  meta: { label: string; value: React.ReactNode }[];
  exitCode: number | null | undefined;
  scan: ReturnType<typeof scanOutcome>;
}) {
  const reduce = useReducedMotion();
  const h = runHeadline(rows);
  const t = headlineText(h, scan);
  const Icon = h.kind === "confirmed" ? ShieldCheck : h.kind === "no-violation" ? Minus : CircleDashed;
  return (
    <motion.section
      aria-live="polite"
      aria-label="Run outcome"
      initial={reduce ? false : { opacity: 0, y: 12, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.45, ease: [0.2, 0.8, 0.2, 1] }}
      className={cn(
        "relative overflow-hidden rounded-card border bg-surface px-6 py-5 shadow-card",
        h.kind === "confirmed" && "border-accent/60 shadow-glow",
        h.kind === "no-violation" && "border-border-strong",
        h.kind === "unknown" && "border-dashed border-unknown/70",
      )}
    >
      {h.kind === "confirmed" ? (
        <motion.div
          aria-hidden
          className="pointer-events-none absolute inset-0"
          style={{ background: "radial-gradient(600px 160px at 10% 0%, rgb(var(--accent) / 0.18), transparent)" }}
          initial={reduce ? false : { opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.8, delay: 0.2 }}
        />
      ) : null}
      <div className="relative flex flex-wrap items-start justify-between gap-6">
        <div className="flex min-w-0 items-start gap-4">
          <motion.div
            initial={reduce ? false : { scale: 0.4, rotate: -12, opacity: 0 }}
            animate={{ scale: 1, rotate: 0, opacity: 1 }}
            transition={{ type: "spring", stiffness: 260, damping: 18, delay: 0.15 }}
            className={cn(
              "flex h-14 w-14 shrink-0 items-center justify-center rounded-card",
              h.kind === "confirmed" && "bg-accent text-accent-fg",
              h.kind === "no-violation" && "border border-border-strong text-fg-muted",
              h.kind === "unknown" && "border border-dashed border-unknown text-unknown-fg",
            )}
          >
            <Icon className="h-7 w-7" aria-hidden />
          </motion.div>
          <div className="flex min-w-0 flex-col gap-1">
            <div className="eyebrow">Run outcome</div>
            <h2
              className={cn(
                "text-2xl font-semibold",
                h.kind === "confirmed" ? "text-accent" : h.kind === "unknown" ? "text-unknown-fg" : "text-fg",
              )}
            >
              {t.title}
            </h2>
            <p className="measure text-base text-fg-muted">{t.sub}</p>
            {exitCode !== null && exitCode !== undefined && exitCode !== 0 ? (
              <p className="text-sm text-unknown-fg">
                The run process exited with code {exitCode}; stages that did not finish carry no result.
              </p>
            ) : null}
          </div>
        </div>
        <dl className="grid min-w-0 max-w-[720px] shrink grid-cols-2 gap-x-8 gap-y-3 text-sm">
          {meta.map((m) => (
            <div key={m.label} className="flex min-w-0 flex-col">
              <dt className="text-xs text-fg-subtle">{m.label}</dt>
              <dd className="min-w-0 break-words text-fg">{m.value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </motion.section>
  );
}

/* ------------------------------------------------------------------ */
/* Findings table                                                      */
/* ------------------------------------------------------------------ */

function FilterChips({
  label,
  options,
  value,
  onChange,
  display,
}: {
  label: string;
  options: { value: string; count: number }[];
  value: string;
  onChange: (v: string) => void;
  /** Visible text of a chip (default: its value). */
  display?: (v: string) => string;
}) {
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-1.5" role="group" aria-label={`Filter by ${label}`}>
      <span className="mr-1 text-xs text-fg-subtle">{label}</span>
      {[{ value: "all", count: options.reduce((a, o) => a + o.count, 0) }, ...options].map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn(
            "rounded-sm border px-2 py-0.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
            value === o.value
              ? "border-accent/50 bg-accent/10 text-accent"
              : "border-border bg-surface-2 text-fg-muted hover:text-fg",
          )}
        >
          {o.value === "all" || !display ? o.value : display(o.value)} <span className="tabular opacity-70">{o.count}</span>
        </button>
      ))}
    </div>
  );
}

function countBy<T>(rows: T[], key: (r: T) => string) {
  const m = new Map<string, number>();
  for (const r of rows) m.set(key(r), (m.get(key(r)) ?? 0) + 1);
  return Array.from(m.entries()).map(([value, count]) => ({ value, count }));
}

function FindingsTable({
  rows,
  selectedId,
  onSelect,
}: {
  rows: RunRow[];
  selectedId: string | null;
  onSelect: (r: RunRow) => void;
}) {
  const [cat, setCat] = React.useState("all");
  const [status, setStatus] = React.useState("all");
  const filtered = rows.filter(
    (r) => (cat === "all" || (r.category ?? "unknown") === cat) && (status === "all" || testStatusGroup(r.test_status) === status),
  );
  const columns: Column<RunRow>[] = [
    { id: "rank", header: "Rank", accessor: (r) => r.rank, mono: true, align: "right", width: 64 },
    {
      id: "finding",
      header: "Finding id",
      accessor: (r) => r.finding_id,
      cell: (r) => (
        <span className="block min-w-[160px] max-w-[220px] text-sm 2xl:max-w-[340px]">
          <WrapId value={r.finding_id} coarse />
        </span>
      ),
    },
    {
      id: "category",
      header: "Category",
      accessor: (r) => r.category,
      cell: (r) => <span className="block max-w-[180px] break-words text-sm text-fg">{r.category ?? <NotAvailable />}</span>,
    },
    {
      id: "score",
      header: (
        <span className="inline-flex flex-col leading-tight">
          Model score
          <span className="text-[length:calc(11px+var(--fs-bump))] font-normal normal-case tracking-normal text-fg-subtle">not a verdict</span>
        </span>
      ),
      title: "Ranking prediction from the ranking model; it is not a verdict.",
      accessor: (r) => r.score,
      mono: true,
      align: "right",
      width: 110,
      cell: (r) => formatScore(r.score),
    },
    {
      id: "verdict",
      header: "Verdict",
      accessor: (r) => r.outcome?.verdict ?? null,
      sortable: false,
      cell: (r) => (
        <VerdictBadge
          verdict={r.outcome?.verdict}
          execution_status={r.outcome?.execution_status}
          reason_code={r.outcome?.reason_code}
          testStatus={r.test_status}
          size="sm"
        />
      ),
    },
  ];
  return (
    <DataTable
      rows={filtered}
      columns={columns}
      getRowId={(r) => r.finding_id}
      initialSort={{ id: "rank", dir: "asc" }}
      onRowClick={onSelect}
      selectedId={selectedId}
      dense
      maxHeight={360}
      caption="Ranked findings of this run"
      detailLabel="Show test status, scanner and check"
      renderDetail={(r) => (
        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1.5 text-sm">
          <dt className="text-fg-subtle">Test status</dt>
          <dd className="measure min-w-0 text-fg-muted">{r.test_status ?? "not recorded"}</dd>
          <dt className="text-fg-subtle">Scanner / check</dt>
          <dd className="min-w-0 text-fg-muted">
            <WrapId value={`${r.scanner ?? "scanner not recorded"}${r.check ? ` / ${r.check}` : ""}`} coarse />
          </dd>
          {r.outcome?.reason_code ? (
            <>
              <dt className="text-fg-subtle">Reason code</dt>
              <dd className="font-mono text-fg-muted">{r.outcome.reason_code}</dd>
            </>
          ) : null}
        </dl>
      )}
      filter={
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          <FilterChips label="Category" options={countBy(rows, (r) => r.category ?? "unknown")} value={cat} onChange={setCat} />
          <FilterChips
            label="Test status"
            options={countBy(rows, (r) => testStatusGroup(r.test_status))}
            value={status}
            onChange={setStatus}
            display={(g) => (g === "tested" ? "tested" : `${VERDICT_LABELS.none}: ${g}`)}
          />
        </div>
      }
      empty={<EmptyState compact title="No findings match the filters" />}
    />
  );
}

/* ------------------------------------------------------------------ */
/* Manifest + registry                                                 */
/* ------------------------------------------------------------------ */

function ResultBanner({ ok, okText, failText, unknownText }: { ok: boolean | null | undefined; okText: string; failText: string; unknownText: string }) {
  if (ok === true)
    return (
      <div className="flex items-center gap-2 rounded-md border border-accent/50 bg-accent/10 px-3 py-2 text-sm font-semibold text-accent">
        <ShieldCheck className="h-4 w-4" aria-hidden />
        {okText}
      </div>
    );
  return (
    <div className="flex items-center gap-2 rounded-md border border-dashed border-unknown/70 bg-unknown/5 px-3 py-2 text-sm font-semibold text-unknown-fg">
      <TriangleAlert className="h-4 w-4" aria-hidden />
      {ok === false ? failText : unknownText}
    </div>
  );
}

function CommandOutput({ output, command }: { output?: unknown; command?: unknown }) {
  const text = typeof output === "string" ? output : output ? JSON.stringify(output, null, 1) : "";
  const cmd = Array.isArray(command) ? command.join(" ") : typeof command === "string" ? command : "";
  if (!text && !cmd) return null;
  return (
    <details className="group text-sm">
      <summary className="cursor-pointer select-none text-fg-subtle hover:text-fg">Command output</summary>
      {cmd ? <code className="mt-2 block break-all font-mono text-xs text-fg-muted">$ {cmd}</code> : null}
      {text ? (
        <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-all rounded-md bg-surface-2 px-3 py-2 font-mono text-xs text-fg-muted">
          {text}
        </pre>
      ) : null}
    </details>
  );
}

function useTicker(active: boolean) {
  const [start, setStart] = React.useState<number | null>(null);
  const [now, setNow] = React.useState(Date.now());
  React.useEffect(() => {
    if (!active) {
      setStart(null);
      return;
    }
    setStart(Date.now());
    const id = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(id);
  }, [active]);
  return start === null ? 0 : Math.max(0, now - start);
}

function ProgressRow({ label, ms }: { label: string; ms: number }) {
  return (
    <div className="flex flex-col gap-2" role="status" aria-live="polite">
      <div className="flex items-center justify-between text-sm text-fg-muted">
        <span className="inline-flex items-center gap-2">
          <Loader2 className="h-4 w-4 animate-spin text-accent motion-reduce:animate-none" aria-hidden />
          {label}
        </span>
        <span className="tabular font-mono">{formatMs(ms)}</span>
      </div>
      <div className="relative h-1.5 overflow-hidden rounded-full bg-surface-3">
        <motion.div
          className="absolute inset-y-0 w-1/3 rounded-full bg-accent/70"
          initial={{ x: "-100%" }}
          animate={{ x: ["-100%", "300%"] }}
          transition={{ duration: 1.4, ease: "easeInOut", repeat: Infinity }}
        />
      </div>
    </div>
  );
}

function ManifestPanel({ runId, row, attempts }: { runId: string; row: RunRow | null; attempts: ReturnType<typeof attemptsOf> }) {
  const attemptId = row?.outcome?.attempt_id ?? null;
  const attempt = attempts.find((a) => a.attempt_id === attemptId);
  const hasManifest = attempt ? attempt.has_manifest !== false : false;
  const manifest = useManifest(runId, hasManifest ? attemptId : null);
  const validate = useValidateManifest(runId);
  const ms = useTicker(validate.isPending);
  React.useEffect(() => validate.reset(), [attemptId]); // eslint-disable-line react-hooks/exhaustive-deps
  const result = validate.data as (Record<string, unknown> & { ok?: boolean | null; problems?: unknown[] }) | undefined;

  return (
    <Panel
      title="Evidence manifest"
      icon={FileJson}
      description={
        attemptId ? (
          <span className="font-mono text-xs">{attemptId}</span>
        ) : (
          "Select a finding with an attempt to see its manifest."
        )
      }
      actions={
        hasManifest && attemptId ? (
          <Button size="sm" variant="outline" disabled={validate.isPending} onClick={() => validate.mutate(attemptId)}>
            {validate.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <FileCheck2 aria-hidden />}
            Validate manifest
          </Button>
        ) : null
      }
      footer={<SourcesFootnote response={manifest.data} />}
    >
      <div className="flex flex-col gap-3">
        {validate.isPending ? <ProgressRow label="Running the independent manifest validation" ms={ms} /> : null}
        {validate.isError ? <ErrorState compact title="Validation request failed: result unknown" error={validate.error} /> : null}
        {result ? (
          <div className="flex flex-col gap-2">
            <ResultBanner
              ok={result.ok}
              okText="Independent validation passed"
              failText="Validation reported problems"
              unknownText="Validation produced no result: unknown"
            />
            {Array.isArray(result.problems) && result.problems.length ? (
              <ul className="list-disc pl-5 text-sm text-unknown-fg">
                {result.problems.map((p, i) => (
                  <li key={i}>{typeof p === "string" ? p : JSON.stringify(p)}</li>
                ))}
              </ul>
            ) : null}
            <CommandOutput output={result.output} command={result.command} />
          </div>
        ) : null}
        {!row ? (
          <EmptyState compact icon={FileJson} title="No finding selected" />
        ) : !attempt || !hasManifest ? (
          <EmptyState
            compact
            icon={CircleDashed}
            title="No evidence manifest for this finding"
            description={
              attempt
                ? "The attempt did not write a manifest, so there is no evidence to inspect. Its outcome stays as recorded."
                : "No attempt was run for this finding: Not tested (unknown). Its outcome is unknown, not negative."
            }
          />
        ) : manifest.isPending ? (
          <SkeletonBlock height={280} />
        ) : manifest.isError ? (
          <ErrorState compact title="Manifest not available" error={manifest.error} />
        ) : (
          <JsonViewer data={manifest.data} expandDepth={1} maxHeight={360} rootLabel="manifest.json" />
        )}
      </div>
    </Panel>
  );
}

function RegistryPanel({ runId, row, verify }: { runId: string; row: RunRow | null; verify: ReturnType<typeof useVerifyRegistry> }) {
  const registry = useRegistry(runId);
  const ms = useTicker(verify.isPending);
  const records = registryRecordsOf(registry.data);
  const rec: RegistryRecord | undefined = records.find((r) => r.finding_id === row?.finding_id) ?? records[0];
  const result = verify.data as (Record<string, unknown> & { ok?: boolean | null; problems?: unknown[]; records?: RegistryRecord[] }) | undefined;

  const field = (label: string, node: React.ReactNode) => (
    <div className="flex min-w-0 items-center justify-between gap-3 border-b border-border py-2 last:border-b-0">
      <dt className="shrink-0 text-sm text-fg-subtle">{label}</dt>
      <dd className="min-w-0 truncate text-right text-sm text-fg">{node}</dd>
    </div>
  );
  const flag = (v: boolean | null | undefined, yes: string, no: string) =>
    v === true ? <span className="text-accent">{yes}</span> : v === false ? <span className="text-unknown-fg">{no}</span> : <NotAvailable />;

  return (
    <Panel
      id="run-registry"
      title="Registry record"
      icon={Stamp}
      description="On-chain commitment of the evidence manifest."
      actions={
        records.length ? (
          <Button size="sm" variant="outline" disabled={verify.isPending} onClick={() => verify.mutate()}>
            {verify.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <ShieldCheck aria-hidden />}
            Verify registry
          </Button>
        ) : null
      }
      footer={<SourcesFootnote response={registry.data} />}
    >
      {registry.isPending ? (
        <SkeletonBlock lines={5} />
      ) : registry.isError ? (
        <ErrorState compact title="Registry not available" error={registry.error} />
      ) : !rec ? (
        <EmptyState
          compact
          icon={Stamp}
          title="No registry record for this run"
          description="Nothing was committed (for example no attempt reached a verdict with a manifest)."
        />
      ) : (
        <div className="flex flex-col gap-3">
          {row && rec.finding_id !== row.finding_id && records.length ? (
            <p className="text-sm text-fg-subtle">No record for the selected finding; showing the run's first record.</p>
          ) : null}
          <dl className="flex flex-col">
            {field("Record id", <span className="font-mono">{String(rec.record_id)}</span>)}
            {field("Finding", <span className="font-mono text-xs" title={String(rec.finding_id ?? "")}>{String(rec.finding_id ?? "not recorded")}</span>)}
            {field("Block", typeof rec.block === "number" ? <span className="tabular font-mono">{formatInt(rec.block)}</span> : <NotAvailable />)}
            {field("Report hash", <HashChip value={rec.report_hash} />)}
            {field("Manifest sha256", <HashChip value={rec.manifest_sha256} />)}
            {field("Transaction", <HashChip value={rec.tx} />)}
            {field("Recorded check", flag(rec.ok, "ok", "failed"))}
            {field("Bundle valid", flag(rec.bundle_valid, "yes", "no"))}
            {field("Revoked", rec.revoked === true ? <span className="text-unknown-fg">revoked</span> : rec.revoked === false ? <span className="text-fg-muted">no</span> : <NotAvailable />)}
          </dl>
          {verify.isPending ? <ProgressRow label="Re-verifying the registry against the chain" ms={ms} /> : null}
          {verify.isError ? <ErrorState compact title="Verification request failed: result unknown" error={verify.error} /> : null}
          {result ? (
            <div className="flex flex-col gap-2">
              <ResultBanner
                ok={result.ok}
                okText={`Registry verified: ${formatInt(Array.isArray(result.records) ? result.records.length : null)} record(s) match`}
                failText="Registry verification reported problems"
                unknownText="Registry verification produced no result: unknown"
              />
              {Array.isArray(result.problems) && result.problems.length ? (
                <ul className="list-disc pl-5 text-sm text-unknown-fg">
                  {result.problems.map((p, i) => (
                    <li key={i}>{typeof p === "string" ? p : JSON.stringify(p)}</li>
                  ))}
                </ul>
              ) : null}
              <CommandOutput output={result.output} command={result.command} />
            </div>
          ) : null}
        </div>
      )}
    </Panel>
  );
}

/* ------------------------------------------------------------------ */
/* Composite                                                           */
/* ------------------------------------------------------------------ */

function pickDefaultRow(rows: RunRow[]): RunRow | null {
  return (
    rows.find((r) => r.outcome?.verdict === "CONFIRMED") ??
    rows.find((r) => !!r.outcome?.verdict) ??
    [...rows].sort((a, b) => (a.rank ?? 1e9) - (b.rank ?? 1e9))[0] ??
    null
  );
}

export function RunResults({ runId, exitCode }: { runId: string; exitCode?: number | null }) {
  const run = useRun(runId);
  const source = useRunSource(runId);
  const attemptsQ = useRunAttempts(runId);
  // Registry verification is shared by the next-actions row and the registry panel (one result shown).
  const registryQ = useRegistry(runId);
  const verify = useVerifyRegistry(runId);
  const detail = runDetailOf(run.data);
  const report = detail?.report ?? null;
  const rows = React.useMemo(() => (Array.isArray(report?.rows) ? report!.rows : []), [report]);
  const [selectedId, setSelectedId] = React.useState<string | null>(null);
  React.useEffect(() => setSelectedId(null), [runId]);
  const selected = rows.find((r) => r.finding_id === selectedId) ?? pickDefaultRow(rows);
  const attempts = attemptsOf(attemptsQ.data);
  const lines = findingLines(source.data);
  const selLines = selected ? lines.get(selected.finding_id) : undefined;
  // A selected finding without a line range highlights nothing (other findings' lines would mislead).
  const highlights = selected && !selLines ? [] : Array.from(lines.entries()).map(([id, l]) => ({
    start: l.start,
    end: l.end,
    label: id === selected?.finding_id ? `rank ${selected.rank ?? "?"}` : undefined,
    active: id === selected?.finding_id,
  }));

  if (run.isPending) return <SkeletonBlock height={180} />;
  if (run.isError || !detail)
    return <ErrorState title="Run report not available: outcome unknown" error={run.error} onRetry={() => void run.refetch()} />;
  if (!report)
    return (
      <ErrorState
        title="This run wrote no report: outcome unknown"
        error={detail.missing?.length ? `missing: ${detail.missing.join(", ")}` : undefined}
        onRetry={() => void run.refetch()}
      />
    );

  const ranker = report.ranker as Record<string, unknown> | string | null;
  const rankerId = typeof ranker === "string" ? ranker : typeof ranker?.model_id === "string" ? (ranker.model_id as string) : null;
  const res = report.jobs?.resources;
  const prov = report.provider as unknown;
  const providerModel: { label: string; full: string | null } =
    prov && typeof prov === "object"
      ? (() => {
          const p = prov as Record<string, unknown>;
          const id = typeof p.model_id === "string" ? p.model_id : null;
          const name = typeof p.provider === "string" ? p.provider : null;
          return { label: id ? (name ? `${name} ${id}` : id) : "not recorded", full: typeof p.model_version === "string" ? `${id} ${p.model_version}` : id };
        })()
      : { label: typeof prov === "string" ? prov : "not recorded", full: null };
  const meta = [
    { label: "Contract", value: report.contract?.path ? <WrapId value={report.contract.path} className="text-xs" /> : "not recorded" },
    { label: "Generation model", value: <span title={providerModel.full ?? undefined}>{providerModel.label}</span> },
    { label: "Ranker", value: rankerId ? <WrapId value={rankerId} coarse className="text-xs" /> : "not recorded" },
    { label: "Wall time", value: <span className="tabular">{formatMs((report as Record<string, unknown>).total_ms_before_report as number | null ?? res?.wall_time_ms ?? null)}</span> },
    { label: "Model calls", value: <span className="tabular">{formatInt(res?.llm_calls ?? null)}</span> },
    { label: "Written", value: formatDate(report.written_at) },
  ];

  return (
    <div className="flex flex-col gap-6">
      <VerdictCard rows={rows} meta={meta} exitCode={exitCode} scan={scanOutcome(report.stages as unknown as { stage: string; [k: string]: unknown }[])} />
      <ResultMeaning
        runId={runId}
        headline={runHeadline(rows)}
        rows={rows}
        attempts={attempts}
        contract={report.contract}
        registryRecords={registryQ.data ? registryRecordsOf(registryQ.data).length : null}
        verifyPending={verify.isPending}
        onVerifyRegistry={() => {
          verify.mutate();
          document.getElementById("run-registry")?.scrollIntoView({ behavior: "smooth", block: "start" });
        }}
      />

      <Panel
        title="Ranked findings"
        icon={ListOrdered}
        description={
          <>
            Select a row to show its lines, <Term k="evidence_manifest">evidence manifest</Term> and{" "}
            <Term k="registry_record">registry record</Term>. <Term k="model_score">Model scores</Term> rank findings; they
            are not verdicts.
          </>
        }
        actions={
          <Button asChild size="sm" variant="ghost">
            <Link to={`/runs/${encodeURIComponent(runId)}`}>
              Run details
              <ArrowRight aria-hidden />
            </Link>
          </Button>
        }
        footer={<SourcesFootnote response={detail} />}
      >
        <div className="flex flex-col gap-4">
          <FindingsTable rows={rows} selectedId={selected?.finding_id ?? null} onSelect={(r) => setSelectedId(r.finding_id)} />
          <VerdictLegend compact={false} />
          {typeof report.disclaimer === "string" ? (
            <About label="About these results">
              <p>{report.disclaimer}</p>
            </About>
          ) : null}
        </div>
      </Panel>

      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
        <Panel
          title="Source"
          icon={FileCode2}
          flush
          description={
            selected ? (
              selLines ? (
                <span>
                  Lines {selLines.start}
                  {selLines.end !== selLines.start ? `-${selLines.end}` : ""} for{" "}
                  <WrapId value={selected.finding_id} coarse className="text-xs" />
                </span>
              ) : (
                <span>
                  No line range recorded for this finding (<WrapId value={selected.finding_id} coarse className="text-xs" />)
                </span>
              )
            ) : undefined
          }
          footer={<SourcesFootnote response={source.data} />}
          className="min-h-0"
        >
          {source.isPending ? (
            <div className="px-6 pb-6">
              <SkeletonBlock height={360} />
            </div>
          ) : source.isError || !source.data?.text ? (
            <div className="px-6 pb-6">
              <ErrorState compact title="Source not available" error={source.error ?? (source.data?.missing ?? []).join(", ")} />
            </div>
          ) : (
            <CodeViewer
              code={source.data.text}
              lang="solidity"
              highlights={highlights}
              maxHeight={520}
              filename={source.data.path ?? undefined}
              className="rounded-none border-0"
            />
          )}
        </Panel>
        <div className="flex min-w-0 flex-col gap-6">
          <ManifestPanel runId={runId} row={selected} attempts={attempts} />
          <RegistryPanel runId={runId} row={selected} verify={verify} />
        </div>
      </div>
    </div>
  );
}
