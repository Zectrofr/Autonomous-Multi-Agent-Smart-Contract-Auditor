import * as React from "react";
import { FlaskConical, Search, ShieldCheck, Tags } from "lucide-react";
import {
  BarChart,
  DataTable,
  ErrorState,
  KpiCard,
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
  type PillTone,
  WrapId,
} from "@/components";
import { Input } from "@/components/ui/input";
import { SimpleTooltip } from "@/components/ui/tooltip";
import {
  useVerification,
  type CaseSide,
  type LabelSnapshot,
  type RerunTarget,
  type Verification,
  type VerificationCase,
} from "@/lib/api";
import { formatDate, formatInt, formatPct, formatShare, isAvailable } from "@/lib/format";
import { verdictLabel } from "@/lib/verdicts";
import { cn } from "@/lib/utils";
import { useSearchParams } from "react-router-dom";

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const n = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

const REVIEW_TONE: Record<string, PillTone> = {
  AUTO_VALIDATED: "accent",
  REVIEWED: "accent",
  UNREVIEWED: "unknown",
};
const REVIEW_LABEL: Record<string, string> = {
  AUTO_VALIDATED: "Auto-validated",
  REVIEWED: "Reviewed",
  UNREVIEWED: "Unreviewed",
};

export default function VerificationPage() {
  const q = useVerification();
  return (
    <>
      <PageHeader
        title="Verification"
        description={
          <>
            Reference cases with their <Term k="faulty_patched">faulty / patched fixtures</Term>,{" "}
            <Term k="label_snapshot">label snapshots</Term>, and outcomes of generated recipes.
          </>
        }
      />
      {q.isPending ? (
        <div className="flex flex-col gap-6">
          <KpiGrid cols={4}>
            {Array.from({ length: 4 }).map((_, i) => (
              <KpiCard key={i} label="Loading" value={null} loading />
            ))}
          </KpiGrid>
          <SkeletonBlock height={420} />
          <SkeletonBlock height={300} />
        </div>
      ) : q.isError ? (
        <ErrorState title="Could not load /api/verification" error={q.error} onRetry={() => void q.refetch()} />
      ) : (
        <VerificationContent data={q.data} />
      )}
    </>
  );
}

function VerificationContent({ data }: { data: Verification }) {
  const cases = Array.isArray(data.cases) ? data.cases : [];
  const counts = isObj(data.status_counts) ? (data.status_counts as Record<string, number>) : {};
  const kp = data.kpis;
  const total = kp?.cases_total ?? null;
  const note = typeof (data as unknown as Obj).note === "string" ? ((data as unknown as Obj).note as string) : null;

  return (
    <div className="flex flex-col gap-6">
      <KpiGrid cols={4} data-tour="verification-kpis">
        <KpiCard label="Reference cases" value={total} unit="cases" sub={<StatusCounts counts={counts} />} />
        <KpiCard
          label="Validated cases"
          value={kp?.validated_cases ?? null}
          unit={`of ${formatInt(total)}`}
          sub="Status AUTO_VALIDATED or REVIEWED in case.json"
          emphasis
        />
        <KpiCard
          label="Meet auto criteria now"
          value={kp?.qualifies_now ?? null}
          unit={`of ${formatInt(total)}`}
          sub="auto_validation.qualifies is true"
        />
        <KpiCard
          label="Variants pinned"
          value={kp?.variants_pinned ?? null}
          unit={`of ${formatInt(kp?.variants_total ?? null)}`}
          sub={
            <>
              Paired faulty / patched <Term k="variant">variants</Term> accepted and pinned
            </>
          }
        />
      </KpiGrid>

      <CasesPanel data={data} cases={cases} note={note} />
      <SnapshotsPanel data={data} />
      <GeneratedPanel data={data} />
    </div>
  );
}

function StatusCounts({ counts }: { counts: Record<string, number> }) {
  const entries = Object.entries(counts);
  if (!entries.length) return <NotAvailable label="status counts not available" />;
  return (
    <span className="flex flex-wrap gap-x-3 gap-y-1">
      {entries.map(([k, v]) => (
        <span key={k} className="tabular">
          {REVIEW_LABEL[k] ?? k}: <span className="font-semibold text-fg">{formatInt(v)}</span>
        </span>
      ))}
    </span>
  );
}

/* ------------------------------------------------------------------ */

function SideCell({ side }: { side: CaseSide | null }) {
  if (!side) return <NotAvailable label="no outcome recorded" />;
  const replays = Array.isArray(side.replays_violated) ? (side.replays_violated as unknown[]) : null;
  const violated = replays ? replays.filter((r) => r === true).length : null;
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1" title={side.reason_code ?? undefined}>
      <VerdictBadge
        verdict={side.verdict}
        execution_status={side.execution_status}
        reason_code={side.reason_code}
        size="sm"
      />
      <span className="flex flex-wrap gap-x-2 text-xs text-fg-subtle">
        {replays ? (
          <span className="tabular">
            {violated}/{replays.length} replays violated
          </span>
        ) : null}
      </span>
    </div>
  );
}

/** One side (faulty or patched) of the newest reference re-run: one badge when every target agrees. */
function RerunSideCell({ targets }: { targets: RerunTarget[] | undefined }) {
  if (!targets || targets.length === 0) return <span className="text-xs text-fg-muted">no attempt for this side</span>;
  const key = (t: RerunTarget) => `${t.verdict ?? ""}|${t.execution_status ?? ""}|${t.reason_code ?? ""}`;
  const same = targets.every((t) => key(t) === key(targets[0]));
  const names = targets.map((t) => t.target ?? "?").join(", ");
  if (same) {
    const t = targets[0];
    return (
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1" title={targets.map((x) => x.attempt_id).join("\n")}>
        <VerdictBadge verdict={t.verdict} execution_status={t.execution_status} reason_code={t.reason_code} size="sm" />
        <span className="tabular text-xs text-fg-muted">
          {formatInt(targets.length)} of {formatInt(targets.length)} ({names})
        </span>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-1">
      {targets.map((t) => (
        <div key={t.attempt_id ?? t.target} className="flex flex-wrap items-center gap-2" title={t.attempt_id ?? undefined}>
          <span className="w-9 font-mono text-xs text-fg-muted">{t.target ?? "?"}</span>
          <VerdictBadge verdict={t.verdict} execution_status={t.execution_status} reason_code={t.reason_code} size="sm" />
        </div>
      ))}
    </div>
  );
}

function TriggerCell({ c, earlierRun }: { c: VerificationCase; earlierRun: string | null }) {
  const rr = c.rerun;
  return (
    <div className="flex min-w-[250px] flex-col gap-2">
      {rr ? (
        <div className="grid grid-cols-[56px_1fr] items-center gap-x-2 gap-y-1.5">
          <span className="text-xs font-medium text-fg-muted">faulty</span>
          <RerunSideCell targets={rr.faulty} />
          <span className="text-xs font-medium text-fg-muted">patched</span>
          <RerunSideCell targets={rr.patched} />
        </div>
      ) : (
        <span className="text-sm text-fg-muted">Not in latest re-run</span>
      )}
      {c.faulty || c.patched ? (
        <details className="text-xs">
          <summary className="cursor-pointer select-none text-fg-muted hover:text-fg">
            Earlier run, before any review{earlierRun ? <span className="whitespace-nowrap"> (case manifest run <span className="font-mono">{earlierRun}</span>)</span> : null}
          </summary>
          <div className="mt-2 grid grid-cols-[56px_1fr] items-center gap-x-2 gap-y-1.5">
            <span className="text-xs font-medium text-fg-muted">faulty</span>
            <SideCell side={c.faulty} />
            <span className="text-xs font-medium text-fg-muted">patched</span>
            <SideCell side={c.patched} />
          </div>
        </details>
      ) : null}
    </div>
  );
}

/** Auto-validated earlier but the criteria are not met now: say when it was validated and which checks fail. */
function AutoCriteriaCell({ c }: { c: VerificationCase }) {
  const av = c.auto_validation;
  if (!av || av.qualifies === null || av.qualifies === undefined) return <NotAvailable />;
  const failed = Array.isArray(av.failed) ? av.failed : [];
  if (av.qualifies) return <StatusPill status="ok" label="meets criteria" tone="accent" />;
  const detail = isObj(av.failed_detail) ? (av.failed_detail as Record<string, string | null>) : {};
  const drifted = c.review_status === "AUTO_VALIDATED";
  return (
    <div className="flex min-w-[200px] max-w-[250px] flex-col gap-1 text-xs">
      {drifted ? (
        <span className="text-fg">
          Validated {typeof c.review_date === "string" ? c.review_date : "(date not recorded)"}
          {typeof c.reviewer === "string" ? ` by ${c.reviewer}` : ""}; current criteria not met
          {typeof av.checked_at === "string" ? ` (checked ${formatDate(av.checked_at, { dateOnly: true })})` : ""}:
        </span>
      ) : (
        <span className="text-fg-muted">automated criteria not met:</span>
      )}
      {failed.length ? (
        failed.map((f) => (
          <span key={f} className="text-fg-muted before:mr-1 before:text-fg-subtle before:content-['·']">
            {f.replace(/_/g, " ")}
            {drifted && detail[f] ? <span className="block break-words pl-3 text-fg-subtle">{detail[f]}</span> : null}
          </span>
        ))
      ) : (
        <span className="text-fg-subtle">no criteria listed</span>
      )}
    </div>
  );
}

function CasesPanel({ data, cases, note }: { data: Verification; cases: VerificationCase[]; note: string | null }) {
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const status = params.get("status");
  const setParam = (key: string, value: string | null) =>
    setParams(
      (p) => {
        const next = new URLSearchParams(p);
        if (value) next.set(key, value);
        else next.delete(key);
        return next;
      },
      { replace: true },
    );
  const setQuery = (v: string) => setParam("q", v || null);
  const setStatus = (v: string | null) => setParam("status", v);
  const statuses = Array.from(new Set(cases.map((c) => c.review_status ?? "unknown")));
  const filtered = cases.filter((c) => {
    if (status && (c.review_status ?? "unknown") !== status) return false;
    if (!query) return true;
    const q = query.toLowerCase();
    return [c.case_id, c.class, c.reviewer, c.description].some((v) => typeof v === "string" && v.toLowerCase().includes(q));
  });

  const cm = data.case_manifest;
  const rr = data.reference_rerun ?? null;
  const columns: Column<VerificationCase>[] = [
    {
      id: "review",
      header: "Case / review",
      title: "Case id, class and review status (sorted by review status)",
      accessor: (c) => c.review_status,
      cell: (c) => (
        <div className="flex min-w-[170px] max-w-[210px] flex-col gap-0.5">
          <span className="font-mono text-[length:calc(13.5px+var(--fs-bump))] text-fg">{c.case_id}</span>
          <span className="text-xs text-fg-muted">{c.class ?? "class not available"}</span>
          {typeof c.description === "string" ? (
            <SimpleTooltip content={<span className="block max-w-md">{c.description}</span>}>
              <span tabIndex={0} className="line-clamp-1 text-xs text-fg-subtle">
                {c.description}
              </span>
            </SimpleTooltip>
          ) : null}
          <div className="mt-1.5 flex flex-col items-start gap-1">
            <StatusPill
              status={REVIEW_TONE[c.review_status ?? ""] === "accent" ? "ok" : c.review_status}
              label={REVIEW_LABEL[c.review_status ?? ""] ?? c.review_status ?? "Unknown"}
              tone={REVIEW_TONE[c.review_status ?? ""] ?? "unknown"}
            />
            <span className="flex flex-col text-xs text-fg-subtle">
              {c.reviewer ? <WrapId value={c.reviewer} coarse className="font-sans" /> : <span>no reviewer</span>}
              {typeof c.review_date === "string" ? <span className="whitespace-nowrap tabular">{c.review_date}</span> : null}
            </span>
          </div>
        </div>
      ),
    },
    {
      id: "trigger",
      header: (
        <span className="flex flex-col gap-0.5">
          <span>Reference trigger: faulty / patched</span>
          <span className="font-mono text-[length:calc(12px+var(--fs-bump))] normal-case tracking-normal text-fg-subtle">
            {rr?.run_id ? `re-run ${rr.run_id}` : "re-run not available"}
            {rr?.written_at ? ` · ${formatDate(rr.written_at, { dateOnly: true })}` : ""}
          </span>
        </span>
      ),
      title: rr?.run_id
        ? `Outcome of the reference trigger on the faulty and on the patched fixture (base and pinned variants), from the reference re-run ${rr.run_id}`
        : "Outcome of the reference trigger on the faulty and on the patched fixture",
      sortable: false,
      cell: (c) => <TriggerCell c={c} earlierRun={cm?.run_id ?? null} />,
    },
    {
      id: "auto",
      header: "Auto criteria",
      title: "Automated validation criteria (auto_validation.json)",
      accessor: (c) => (c.auto_validation?.qualifies === null || c.auto_validation?.qualifies === undefined ? null : c.auto_validation.qualifies),
      cell: (c) => <AutoCriteriaCell c={c} />,
    },
    {
      id: "variants",
      header: "Pinned",
      narrowDetail: true,
      title: "Paired variants pinned, of those accepted",
      align: "right",
      accessor: (c) => n(c.variants?.pinned),
      cell: (c) =>
        c.variants && isAvailable(c.variants.total) ? (
          <span className="tabular whitespace-nowrap">
            <span className="font-semibold text-fg">{formatInt(c.variants.pinned)}</span>
            <span className="text-fg-subtle"> of {formatInt(c.variants.total)}</span>
          </span>
        ) : (
          <NotAvailable />
        ),
    },
  ];

  return (
    <Panel
      title="Reference cases"
      icon={ShieldCheck}
      description={
        <>
          Outcomes of the <Term k="reference_trigger">reference trigger</Term> on each case's faulty and patched fixture,
          from the re-run{" "}
          {rr?.run_id ? <span className="whitespace-nowrap font-mono text-fg">{rr.run_id}</span> : <NotAvailable label="re-run not available" />}.
        </>
      }
      about={
        <>
          <p>
            The primary column is the newest reference re-run
            {rr?.run_id ? <> (<span className="font-mono">{rr.run_id}</span>, {formatDate(rr.written_at)}, policy {rr.policy ?? "not recorded"})</> : null}
            , over the validated cases and their pinned variants. A case that was not part of that re-run shows "Not in latest
            rerun". That is not a result.
          </p>
          <p>
            The earlier outcomes were recorded by the case manifest run{" "}
            {cm?.run_id ? <span className="font-mono">{cm.run_id}</span> : "(not available)"}
            {cm?.written_at ? ` on ${formatDate(cm.written_at)}` : ""} before any review. They are kept under "Earlier run
            (before review)" in each row. An unreviewed recipe cannot confirm, so a faulty fixture can show{" "}
            <Term k="UNCONFIRMED">No violation established</Term> there (recorded as UNCONFIRMED / EVIDENCE_INCOMPLETE).
          </p>
          <p>The review status comes from case.json and is never set from this console.</p>
        </>
      }
      footer={<SourcesFootnote response={data} />}
    >
      <div className="flex flex-col gap-4">
        <VerdictLegend />
        {note ? <p className="measure text-base text-fg-muted">{note}</p> : null}
        <DataTable
          rows={filtered}
          columns={columns}
          getRowId={(c) => c.case_id}
          initialSort={{ id: "review", dir: "asc" }}
          caption="Reference cases"
          filter={
            <>
              <div className="relative w-72">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-subtle" aria-hidden />
                <Input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search case, class, reviewer"
                  aria-label="Search cases"
                  className="h-9 pl-9 text-sm"
                />
              </div>
              <div className="flex flex-wrap gap-1" role="group" aria-label="Filter by review status">
                <FilterChip active={status === null} onClick={() => setStatus(null)}>
                  All {formatInt(cases.length)}
                </FilterChip>
                {statuses.map((s) => (
                  <FilterChip key={s} active={status === s} onClick={() => setStatus(status === s ? null : s)}>
                    {REVIEW_LABEL[s] ?? s} {formatInt(cases.filter((c) => (c.review_status ?? "unknown") === s).length)}
                  </FilterChip>
                ))}
              </div>
              <span className="ml-auto text-sm text-fg-subtle">
                {formatInt(filtered.length)} of {formatInt(cases.length)} shown
              </span>
            </>
          }
        />
      </div>
    </Panel>
  );
}

function FilterChip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "tabular h-9 rounded-md border px-3 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
        active ? "border-accent/50 bg-accent/10 text-accent" : "border-border-strong text-fg-muted hover:bg-surface-2 hover:text-fg",
      )}
    >
      {children}
    </button>
  );
}

/* ------------------------------------------------------------------ */

const LABEL_ORDER = ["POSITIVE", "NEGATIVE_SCOPE", "UNLABELED"];
const LABEL_TEXT: Record<string, string> = {
  POSITIVE: "Positive",
  NEGATIVE_SCOPE: "Negative (scoped)",
  UNLABELED: "Unlabeled",
};

function SnapshotsPanel({ data }: { data: Verification }) {
  const snaps = [...(Array.isArray(data.snapshots) ? data.snapshots : [])].sort((a, b) =>
    b.version.localeCompare(a.version, "en-US", { numeric: true }),
  );
  return (
    <Panel
      title="Label snapshots"
      icon={Tags}
      description={
        <>
          Verifier labels frozen per version. POSITIVE comes from a <Term k="CONFIRMED">Confirmed</Term> attempt;
          NEGATIVE_SCOPE from a reviewed <Term k="VERIFIED_NEGATIVE_SCOPE">Verified negative (scoped)</Term> outcome for one
          property and scope. UNLABELED means no reviewed label exists (not tested, not testable, failed or no violation
          established): it is unknown, not negative.
        </>
      }
      footer={<SourcesFootnote sources={(data.sources ?? []).filter((s): s is string => typeof s === "string" && s.includes("labels"))} />}
    >
      {snaps.length === 0 ? (
        <NotAvailable label="no label snapshots found" missing={data.missing} />
      ) : (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2 2xl:grid-cols-3">
          {snaps.map((s) => (
            <SnapshotCard key={s.version} s={s} />
          ))}
        </div>
      )}
    </Panel>
  );
}

function SnapshotCard({ s }: { s: LabelSnapshot }) {
  const by = isObj(s.by_label_value) ? (s.by_label_value as Record<string, number>) : {};
  const labels = [...LABEL_ORDER.filter((l) => l in by), ...Object.keys(by).filter((l) => !LABEL_ORDER.includes(l))];
  const total = labels.reduce((a, l) => a + (n(by[l]) ?? 0), 0);
  const bySplit = isObj(s.by_split) ? (s.by_split as unknown as Record<string, Record<string, number>>) : {};
  const outcomes = isObj(s.attempt_outcomes) ? (s.attempt_outcomes as Record<string, number>) : null;
  const records = n((s as Obj).records);
  return (
    <article
      className={cn(
        "flex min-w-0 flex-col gap-3 rounded-md border bg-surface-2/40 p-4",
        s.current ? "border-accent/50" : "border-border",
      )}
    >
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-baseline gap-2">
          <h3 className="text-xl font-semibold text-fg">{s.version}</h3>
          <span className="text-xs text-fg-subtle">{formatDate(s.built_at)}</span>
        </div>
        <div className="flex flex-wrap gap-1">
          {s.current ? <StatusPill status="ok" label="used by promoted models" tone="accent" /> : null}
          {s.latest ? <StatusPill status="ok" label="latest" tone="active" /> : null}
        </div>
      </header>
      <div className="text-sm text-fg-muted">
        <span className="tabular font-semibold text-fg">{formatInt(records ?? total)}</span> records
        {typeof (s as Obj).rule_version === "string" ? (
          <span className="ml-2 font-mono text-xs text-fg-subtle">{(s as Obj).rule_version as string}</span>
        ) : null}
      </div>
      <ul className="flex flex-col gap-2" aria-label={`Label values in ${s.version}`}>
        {labels.map((l) => {
          const v = n(by[l]);
          const unl = l === "UNLABELED";
          return (
            <li key={l} className="grid grid-cols-[148px_1fr_auto] items-center gap-3 text-sm">
              <span className={cn("truncate", unl ? "text-unknown-fg" : "text-fg-muted")}>{LABEL_TEXT[l] ?? l}</span>
              <div className="h-3 min-w-0 rounded-sm bg-surface-2">
                {v !== null && total > 0 && v > 0 ? (
                  <div
                    className={cn(
                      "h-full rounded-r-[3px]",
                      l === "POSITIVE" && "bg-accent",
                      l === "NEGATIVE_SCOPE" && "bg-[#64748B]",
                      unl && "border border-dashed border-unknown/80 bg-unknown/20",
                      !LABEL_ORDER.includes(l) && "bg-[#64748B]",
                    )}
                    style={{ width: `${Math.max(1.5, (v / total) * 100)}%` }}
                  />
                ) : null}
              </div>
              <span className="tabular min-w-[96px] text-right">
                <span className="font-semibold text-fg">{formatInt(v)}</span>
                <span className="ml-1.5 text-xs text-fg-subtle">{formatShare(v, total)}</span>
              </span>
            </li>
          );
        })}
      </ul>
      {Object.keys(bySplit).length ? (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-fg-subtle">
                <th className="py-1 pr-2 font-medium">Split</th>
                {labels.map((l) => (
                  <th key={l} className="py-1 pr-2 text-right font-medium">
                    {LABEL_TEXT[l] ?? l}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(bySplit).map(([split, row]) => (
                <tr key={split} className="border-t border-border/60">
                  <td className="py-1 pr-2 text-fg-muted">{split}</td>
                  {labels.map((l) => (
                    <td key={l} className="tabular py-1 pr-2 text-right text-fg">
                      {isObj(row) && isAvailable(row[l]) ? formatInt(row[l]) : <span className="text-fg-subtle">not listed</span>}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {outcomes ? (
        <details className="text-xs">
          <summary className="cursor-pointer text-fg-subtle hover:text-fg">Attempt outcomes behind the labels</summary>
          <ul className="mt-2 flex flex-col gap-1">
            {Object.entries(outcomes).map(([k, v]) => (
              <li key={k} className="flex justify-between gap-2">
                <span className="text-fg-muted">
                  {/^[A-Z_]+\/[A-Za-z_]+$/.test(k) ? (
                    <>
                      {verdictLabel(k.split("/")[1] === "None" ? null : k.split("/")[1])}{" "}
                    </>
                  ) : null}
                  <span className="font-mono text-fg-subtle">{k}</span>
                </span>
                <span className="tabular text-fg">{formatInt(v)}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </article>
  );
}

/* ------------------------------------------------------------------ */

interface GenEntry {
  gen_id: string;
  category: string | null;
  seeds: Record<string, string> | null;
  qualifies: boolean | null;
  failed: string[];
  confirm: unknown;
}

const BATCH_STATUS_LABEL: Record<string, string> = {
  not_accepted: "Not accepted",
  accepted: "Accepted",
  confirmed: "Confirmed",
  unsupported: "Unsupported",
};

function GeneratedPanel({ data }: { data: Verification }) {
  const gen = data.generated;
  const sel = gen && isObj(gen.selection) ? (gen.selection as Obj) : null;
  const batch = gen && isObj(gen.batch) ? (gen.batch as Obj) : null;
  const entries: GenEntry[] = (batch && Array.isArray(batch.entries) ? (batch.entries as unknown[]) : [])
    .filter(isObj)
    .map((e) => ({
      gen_id: String(e.gen_id ?? "unnamed"),
      category: typeof e.category === "string" ? e.category : null,
      seeds: isObj(e.seeds) ? (e.seeds as Record<string, string>) : null,
      qualifies: typeof e.qualifies === "boolean" ? e.qualifies : null,
      failed: Array.isArray(e.failed) ? e.failed.filter((f): f is string => typeof f === "string") : [],
      confirm: e.confirm ?? null,
    }));
  const statusCounts = batch && isObj(batch.status_counts) ? (batch.status_counts as Record<string, number>) : {};
  const genSources = (data.sources ?? []).filter((s): s is string => typeof s === "string" && s.includes("gen-"));

  const columns: Column<GenEntry>[] = [
    { id: "id", header: "Recipe", accessor: (e) => e.gen_id, mono: true },
    { id: "cat", header: "Category", accessor: (e) => e.category },
    {
      id: "seeds",
      header: "Seeds",
      sortable: false,
      cell: (e) =>
        e.seeds ? (
          <span className="flex flex-wrap gap-1">
            {Object.entries(e.seeds).map(([seed, st]) => (
              <span key={seed} className="rounded-sm border border-border-strong px-1.5 font-mono text-xs text-fg-muted">
                seed {seed}: {st}
              </span>
            ))}
          </span>
        ) : (
          <NotAvailable />
        ),
    },
    {
      id: "acc",
      header: "Acceptance",
      accessor: (e) => e.qualifies,
      cell: (e) =>
        e.qualifies === true ? (
          <StatusPill status="ok" label="accepted" tone="accent" />
        ) : e.qualifies === false ? (
          <div className="flex max-w-[340px] flex-wrap items-center gap-1">
            <StatusPill status="not accepted" label="not accepted (unknown)" tone="unknown" />
            {e.failed.map((f) => (
              <span key={f} className="rounded-sm border border-border-strong px-1.5 font-mono text-xs text-fg-muted">
                {f}
              </span>
            ))}
          </div>
        ) : (
          <NotAvailable />
        ),
    },
    {
      id: "confirm",
      header: "Verdict",
      sortable: false,
      cell: (e) => {
        const c = isObj(e.confirm) ? (e.confirm as Obj) : null;
        return (
          <VerdictBadge
            size="sm"
            verdict={c && typeof c.verdict === "string" ? c.verdict : null}
            execution_status={c && typeof c.execution_status === "string" ? c.execution_status : null}
            reason_code={c && typeof c.reason_code === "string" ? c.reason_code : null}
          />
        );
      },
    },
  ];

  const kv = (o: unknown) =>
    isObj(o)
      ? Object.entries(o)
          .map(([k, v]) => ({ label: k.replace(/_/g, " ").toLowerCase(), value: n(v) }))
          .sort((a, b) => (b.value ?? 0) - (a.value ?? 0))
      : [];

  return (
    <Panel
      title="Generated recipes"
      icon={FlaskConical}
      description={
        <>
          Newest selection of <Term k="finding">findings</Term> for recipe generation, and the batch that ran them. A recipe
          that was not accepted or is unsupported produced no verdict: its outcome is unknown, never negative.
        </>
      }
      footer={<SourcesFootnote sources={genSources} />}
    >
      {!gen || (!sel && !batch) ? (
        <NotAvailable label="no generated-recipe runs found" missing={data.missing} />
      ) : (
        <div className="flex flex-col gap-6">
          {sel ? (
            <section className="flex flex-col gap-4" aria-label="Selection">
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <h3 className="font-semibold text-fg">Selection</h3>
                <span className="font-mono text-sm text-fg-subtle">{String(sel.run_id ?? "")}</span>
                {typeof sel.policy_version === "string" ? (
                  <span className="font-mono text-xs text-fg-subtle">{sel.policy_version}</span>
                ) : null}
                {typeof sel.note === "string" ? <span className="text-sm text-fg-muted">{sel.note}</span> : null}
              </div>
              <div className="grid grid-cols-2 gap-3 xl:grid-cols-3 2xl:grid-cols-6">
                <MiniStat label="Candidates" value={n(sel.candidates)} />
                <MiniStat label="Fillable" value={n(sel.fillable)} hint="Candidates a recipe template could be filled for" />
                <MiniStat label="Budget" value={n(sel.budget)} />
                <MiniStat label="Selected" value={n(sel.selected)} />
                <MiniStat label="By rank" value={n(sel.rank_picks)} />
                <MiniStat
                  label="Exploration"
                  value={n(sel.exploration_picks)}
                  sub={isAvailable(n(sel.exploration_probability)) ? `p = ${formatPct(n(sel.exploration_probability))}` : undefined}
                />
              </div>
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <Strata title="Selected by split" rows={kv(sel.selected_by_split)} />
                <Strata title="Selected by category" rows={kv(sel.selected_by_category)} />
              </div>
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                {kv(sel.stage_a_skip_reasons).length ? (
                  <div className="rounded-md border border-border p-4">
                    <h4 className="mb-1 text-sm font-semibold text-fg">Candidates skipped before generation (stage A)</h4>
                    <p className="mb-2 text-sm text-fg-muted">No recipe was built for these: no verdict, unknown.</p>
                    <BarChart
                      data={kv(sel.stage_a_skip_reasons).map((r) => ({ ...r, muted: true }))}
                      orientation="horizontal"
                      height={Math.max(180, kv(sel.stage_a_skip_reasons).length * 30 + 40)}
                      labelWidth={220}
                      valueLabel="Candidates"
                    />
                  </div>
                ) : null}
                {kv(sel.stage_c_outcomes).length ? (
                  <div className="rounded-md border border-border p-4">
                    <h4 className="mb-1 text-sm font-semibold text-fg">Generation outcomes (stage C)</h4>
                    <p className="mb-2 text-sm text-fg-muted">GENERATED means a recipe was built, not that anything was confirmed.</p>
                    <BarChart
                      data={kv(sel.stage_c_outcomes).map((r) => ({ ...r, muted: r.label !== "generated" }))}
                      orientation="horizontal"
                      height={Math.max(180, kv(sel.stage_c_outcomes).length * 34 + 40)}
                      labelWidth={220}
                      valueLabel="Selected findings"
                    />
                  </div>
                ) : null}
              </div>
            </section>
          ) : null}

          {batch ? (
            <section className="flex flex-col gap-3 border-t border-border pt-5" aria-label="Batch">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                <h3 className="font-semibold text-fg">Batch</h3>
                <span className="font-mono text-sm text-fg-subtle">{String(batch.run_id ?? "")}</span>
                {typeof batch.updated_at === "string" ? (
                  <span className="text-sm text-fg-subtle">updated {formatDate(batch.updated_at)}</span>
                ) : null}
                <span className="flex flex-wrap gap-2">
                  {Object.entries(statusCounts).map(([k, v]) => (
                    <StatusPill
                      key={k}
                      status={k}
                      label={`${BATCH_STATUS_LABEL[k] ?? k.replace(/_/g, " ")}: ${formatInt(v)}`}
                      tone={k === "accepted" || k === "confirmed" ? "accent" : "unknown"}
                    />
                  ))}
                </span>
              </div>
              <DataTable
                rows={entries}
                columns={columns}
                getRowId={(e) => e.gen_id}
                maxHeight={420}
                dense
                caption="Generated recipe outcomes"
                empty={<NotAvailable label="no recipe entries in this batch" />}
              />
            </section>
          ) : null}
        </div>
      )}
    </Panel>
  );
}

function MiniStat({ label, value, sub, hint }: { label: string; value: number | null; sub?: string; hint?: string }) {
  const lab = <span className="eyebrow block w-fit">{label}</span>;
  return (
    <div className="flex flex-col gap-1 rounded-md border border-border bg-surface-2/40 px-4 py-3">
      {hint ? (
        <SimpleTooltip content={hint}>
          <span tabIndex={0} className="block w-fit underline decoration-dotted decoration-fg-subtle/60 underline-offset-4">
            {lab}
          </span>
        </SimpleTooltip>
      ) : (
        lab
      )}
      {value === null ? <NotAvailable /> : <span className="tabular text-2xl font-semibold text-fg">{formatInt(value)}</span>}
      {sub ? <span className="text-xs text-fg-subtle">{sub}</span> : null}
    </div>
  );
}

function Strata({ title, rows }: { title: string; rows: { label: string; value: number | null }[] }) {
  const total = rows.reduce((a, r) => a + (r.value ?? 0), 0);
  return (
    <div className="rounded-md border border-border p-4">
      <h4 className="mb-3 text-sm font-semibold text-fg">{title}</h4>
      {rows.length === 0 ? (
        <NotAvailable />
      ) : (
        <ul className="flex flex-col gap-2">
          {rows.map((r) => (
            <li key={r.label} className="grid grid-cols-[140px_1fr_auto] items-center gap-3 text-sm">
              <span className="truncate text-fg-muted">{r.label}</span>
              <div className="h-2.5 rounded-sm bg-surface-2">
                {r.value !== null && total > 0 ? (
                  <div className="h-full rounded-r-[3px] bg-accent" style={{ width: `${Math.max(1, (r.value / total) * 100)}%` }} />
                ) : null}
              </div>
              <span className="tabular min-w-[90px] text-right">
                <span className="font-semibold text-fg">{formatInt(r.value)}</span>
                <span className="ml-1.5 text-xs text-fg-subtle">{formatShare(r.value, total)}</span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

