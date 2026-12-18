import * as React from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Activity, ArrowDownWideNarrow, ArrowUpNarrowWide, FilterX, Search } from "lucide-react";
import {
  DataTable,
  EmptyState,
  ErrorState,
  PageHeader,
  Panel,
  StatusPill,
  Term,
  VerdictBadge,
  VerdictLegend,
  type Column,
  WrapId,
} from "@/components";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useRuns, type RunSummary } from "@/lib/api";
import { formatDate, formatInt, formatMs, formatRelative } from "@/lib/format";
import { VERDICT_LABELS } from "@/lib/verdicts";

/** Verdict counts as badges with their count. `no_verdict` is unknown, never negative. */
export function VerdictCounts({ counts }: { counts: Record<string, number> | null | undefined }) {
  if (!counts) return <span className="text-sm italic text-fg-subtle">not available</span>;
  const order = ["CONFIRMED", "UNCONFIRMED", "VERIFIED_NEGATIVE_SCOPE", "no_verdict"];
  const keys = [...order.filter((k) => k in counts), ...Object.keys(counts).filter((k) => !order.includes(k))];
  if (!keys.length) return <span className="text-sm text-fg-subtle">no findings recorded</span>;
  return (
    <span className="flex flex-col items-start gap-1">
      {keys.map((k) => (
        <span key={k} className="inline-flex items-center gap-1.5">
          <VerdictBadge verdict={k === "no_verdict" ? null : k} size="sm" />
          <span className="tabular text-sm font-semibold text-fg">{formatInt(counts[k])}</span>
        </span>
      ))}
    </span>
  );
}

function stageProblem(r: RunSummary): string | null {
  const s = r.stage_status;
  if (!s || typeof s !== "object") return null;
  const bad = Object.entries(s as Record<string, unknown>).filter(([, v]) => v !== "ok" && v !== "skipped");
  return bad.length ? bad.map(([k, v]) => `${k}: ${String(v)}`).join(", ") : null;
}

const VERDICT_FILTERS: { value: string; label: string }[] = [
  { value: "all", label: "Any outcome" },
  { value: "CONFIRMED", label: `Has ${VERDICT_LABELS.CONFIRMED}` },
  { value: "UNCONFIRMED", label: `Has ${VERDICT_LABELS.UNCONFIRMED}` },
  { value: "VERIFIED_NEGATIVE_SCOPE", label: `Has ${VERDICT_LABELS.VERIFIED_NEGATIVE_SCOPE}` },
  { value: "no_verdict", label: `Has ${VERDICT_LABELS.none}` },
];
const ORIGIN_FILTERS = [
  { value: "all", label: "Console and pipeline" },
  { value: "console", label: "Started from the console" },
  { value: "pipeline", label: "Pipeline runs" },
];
const STUB_FILTERS = [
  { value: "all", label: "Stub and real" },
  { value: "real", label: "Hide stub runs" },
  { value: "stub", label: "Stub runs only" },
];
const SORTS = [
  { value: "date", label: "Date written" },
  { value: "run", label: "Run id" },
  { value: "stage", label: "Stage time" },
];
const DEFAULTS: Record<string, string> = { q: "", verdict: "all", model: "all", origin: "all", stub: "all", sort: "date", dir: "desc" };

/** Filter, search and sort state of the runs list, kept in the URL search params (defaults are left out). */
function useRunsParams() {
  const [params, setParams] = useSearchParams();
  const get = (k: string) => params.get(k) ?? DEFAULTS[k];
  const set = React.useCallback(
    (patch: Record<string, string>) =>
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [k, v] of Object.entries(patch)) {
            if (v === DEFAULTS[k] || v === "") next.delete(k);
            else next.set(k, v);
          }
          return next;
        },
        { replace: true },
      ),
    [setParams],
  );
  const active = Object.keys(DEFAULTS).filter((k) => k !== "sort" && k !== "dir" && get(k) !== DEFAULTS[k]).length;
  return { get, set, active, reset: () => setParams(new URLSearchParams(), { replace: true }) };
}

function sortKey(r: RunSummary, sort: string): string | number | null {
  if (sort === "run") return r.run_id;
  if (sort === "stage") return typeof r.stage_ms_total === "number" ? r.stage_ms_total : null;
  const t = r.written_at ? Date.parse(r.written_at) : NaN;
  return Number.isFinite(t) ? t : null;
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
  width = "w-56",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: { value: string; label: string }[];
  width?: string;
}) {
  const id = React.useId();
  return (
    <div className="flex flex-col gap-1">
      <span id={id} className="text-xs text-fg-subtle">
        {label}
      </span>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger aria-labelledby={id} className={`h-9 text-sm ${width}`}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {options.map((o) => (
            <SelectItem key={o.value} value={o.value}>
              {o.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

export default function RunsPage() {
  const q = useRuns();
  const navigate = useNavigate();
  const p = useRunsParams();
  const query = p.get("q");
  const verdict = p.get("verdict");
  const model = p.get("model");
  const origin = p.get("origin");
  const stub = p.get("stub");
  const sort = p.get("sort");
  const dir = p.get("dir") === "asc" ? "asc" : "desc";
  const runs = React.useMemo(() => {
    const raw: unknown = q.data;
    if (Array.isArray(raw)) return raw as RunSummary[];
    if (raw && typeof raw === "object" && Array.isArray((raw as { runs?: unknown }).runs))
      return (raw as { runs: RunSummary[] }).runs;
    return [];
  }, [q.data]);
  const models = React.useMemo(
    () => Array.from(new Set(runs.map((r) => r.model).filter((m): m is string => typeof m === "string" && !!m))).sort(),
    [runs],
  );
  const filtered = React.useMemo(() => {
    const s = query.trim().toLowerCase();
    const out = runs.filter((r) => {
      if (s && ![r.run_id, r.contract_path].some((v) => typeof v === "string" && v.toLowerCase().includes(s))) return false;
      if (verdict !== "all" && !((r.verdict_counts?.[verdict] ?? 0) > 0)) return false;
      if (model !== "all" && (model === "none" ? typeof r.model === "string" && r.model : r.model !== model)) return false;
      if (origin === "console" && r.console !== true) return false;
      if (origin === "pipeline" && r.console === true) return false;
      if (stub === "stub" && r.stub !== true) return false;
      if (stub === "real" && r.stub === true) return false;
      return true;
    });
    // unknown values (no date, no stage time) always sort last
    return out
      .map((r, i) => ({ r, i, k: sortKey(r, sort) }))
      .sort((a, b) => {
        if (a.k === null && b.k === null) return a.i - b.i;
        if (a.k === null) return 1;
        if (b.k === null) return -1;
        const c =
          typeof a.k === "number" && typeof b.k === "number"
            ? a.k - b.k
            : String(a.k).localeCompare(String(b.k), "en-US", { numeric: true });
        return (dir === "asc" ? c : -c) || a.i - b.i;
      })
      .map((x) => x.r);
  }, [runs, query, verdict, model, origin, stub, sort, dir]);
  const stubCount = runs.filter((r) => r.stub === true).length;
  const noVerdictShown = filtered.reduce((a, r) => a + (r.verdict_counts?.no_verdict ?? 0), 0);

  const columns: Column<RunSummary>[] = [
    {
      id: "run",
      header: "Run",
      sortable: true,
      cell: (r) => (
        <div className="flex flex-col gap-0.5">
          <span className="flex flex-wrap items-center gap-2">
            <Link
              to={`/runs/${encodeURIComponent(r.run_id)}`}
              onClick={(e) => e.stopPropagation()}
              className="block max-w-[250px] font-mono text-[length:calc(13.5px+var(--fs-bump))] text-accent hover:underline 2xl:max-w-none"
            >
              <WrapId value={r.run_id} />
            </Link>
            {r.stub === true ? (
              <span title="Started with the stub pipeline (tests only): its outcomes are not results">
                <StatusPill status="stub" label="stub pipeline" tone="neutral" />
              </span>
            ) : null}
          </span>
          <span className="max-w-[260px] font-mono text-xs text-fg-subtle 2xl:max-w-none">
            {r.model ?? "model not available"}
            {typeof r.provider === "string" ? ` · ${r.provider}` : ""}
            {r.console === true ? " · console" : " · pipeline"}
          </span>
        </div>
      ),
    },
    {
      id: "date",
      header: "Written",
      sortable: true,
      cell: (r) => (
        <div className="flex flex-col whitespace-nowrap">
          <span>{formatDate(r.written_at, { dateOnly: true })}</span>
          <span className="text-xs text-fg-subtle">{formatRelative(r.written_at)}</span>
        </div>
      ),
    },
    {
      id: "contract",
      header: "Contract",
      sortable: false,
      cell: (r) =>
        r.contract_path ? (
          <span className="block max-w-[240px] text-[length:calc(13px+var(--fs-bump))] text-fg-muted 2xl:max-w-[380px]">
            <WrapId value={r.contract_path.split("/").slice(-2).join("/")} title={r.contract_path} coarse />
          </span>
        ) : (
          <span className="italic text-fg-subtle">not available</span>
        ),
    },
    {
      id: "verdicts",
      header: "Findings and outcomes",
      sortable: false,
      cell: (r) => (
        <div className="flex flex-col gap-1">
          <span className="text-xs text-fg-subtle">
            {typeof r.findings === "number" ? `${formatInt(r.findings)} findings` : "findings not available"}
          </span>
          <VerdictCounts counts={r.verdict_counts} />
        </div>
      ),
    },
    {
      id: "duration",
      header: "Stage time",
      align: "right",
      sortable: true,
      cell: (r) => {
        const problem = stageProblem(r);
        return (
          <div className="flex flex-col items-end gap-1 whitespace-nowrap">
            <span className="tabular">{formatMs(r.stage_ms_total)}</span>
            {r.console === true && !r.has_report ? (
              r.interrupted ? (
                <StatusPill status="cancelled" tone="unknown" label="interrupted: outcome unknown" />
              ) : (
                <StatusPill status="running" label="in progress" />
              )
            ) : null}
            {problem ? <StatusPill status="failed" label={problem} /> : null}
          </div>
        );
      },
    },
  ];

  return (
    <>
      <PageHeader
        title="Runs and evidence"
        description={
          <>
            Recorded pipeline runs. Open one for its stages, <Term k="finding">findings</Term>, attempts,{" "}
            <Term k="evidence_manifest">evidence manifests</Term> and <Term k="registry_record">registry records</Term>.
          </>
        }
      />
      {q.isError ? (
        <ErrorState title="Could not load /api/runs" error={q.error} onRetry={() => void q.refetch()} />
      ) : (
        <Panel
          title="Recorded runs"
          icon={Activity}
          description={
            <>
              Every artifacts/&lt;run_id&gt;/report.json with rows. Outcomes count findings per verdict;{" "}
              <Term k="no_verdict">Not tested (unknown)</Term> covers not tested, not testable, failed and timed-out findings.
              It is never a negative. Search, filters and sort are kept in the address, so a filtered view can be linked.
            </>
          }
        >
          <div className="flex flex-col gap-4">
            <div className="flex flex-wrap items-end gap-3">
              <div className="flex flex-col gap-1">
                <label htmlFor="runs-search" className="text-xs text-fg-subtle">
                  Search
                </label>
                <div className="relative w-72">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-subtle" aria-hidden />
                  <Input
                    id="runs-search"
                    value={query}
                    onChange={(e) => p.set({ q: e.target.value })}
                    placeholder="Run id or contract path"
                    className="h-9 pl-9 text-sm"
                  />
                </div>
              </div>
              <FilterSelect label="Outcome present" value={verdict} onChange={(v) => p.set({ verdict: v })} options={VERDICT_FILTERS} />
              <FilterSelect
                label="Model"
                value={model}
                onChange={(v) => p.set({ model: v })}
                width="w-48"
                options={[{ value: "all", label: "Any model" }, ...models.map((m) => ({ value: m, label: m })), { value: "none", label: "Model not recorded" }]}
              />
              <FilterSelect label="Started from" value={origin} onChange={(v) => p.set({ origin: v })} options={ORIGIN_FILTERS} width="w-52" />
              <FilterSelect label="Stub pipeline" value={stub} onChange={(v) => p.set({ stub: v })} options={STUB_FILTERS} width="w-44" />
              <div className="flex flex-col gap-1">
                <span className="text-xs text-fg-subtle">Sort</span>
                <div className="flex items-center gap-1">
                  <Select value={sort} onValueChange={(v) => p.set({ sort: v })}>
                    <SelectTrigger aria-label="Sort runs by" className="h-9 w-40 text-sm">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {SORTS.map((o) => (
                        <SelectItem key={o.value} value={o.value}>
                          {o.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-9"
                    onClick={() => p.set({ dir: dir === "asc" ? "desc" : "asc" })}
                    aria-label={dir === "asc" ? "Asc: ascending, switch to descending" : "Desc: descending, switch to ascending"}
                    title={dir === "asc" ? "Ascending" : "Descending"}
                  >
                    {dir === "asc" ? <ArrowUpNarrowWide aria-hidden /> : <ArrowDownWideNarrow aria-hidden />}
                    {dir === "asc" ? "Asc" : "Desc"}
                  </Button>
                </div>
              </div>
              {p.active ? (
                <Button variant="ghost" size="sm" className="h-9" onClick={p.reset}>
                  <FilterX aria-hidden /> Clear filters
                </Button>
              ) : null}
            </div>
            {!q.isPending ? (
              <p className="text-sm text-fg-subtle" role="status">
                Showing <span className="tabular font-semibold text-fg">{formatInt(filtered.length)}</span> of {formatInt(runs.length)} runs
                {runs.length - filtered.length > 0 ? ` (${formatInt(runs.length - filtered.length)} hidden by the filters)` : ""} ·{" "}
                {formatInt(noVerdictShown)} findings with no verdict in the runs shown · {formatInt(stubCount)} stub{" "}
                {stubCount === 1 ? "run" : "runs"} recorded
              </p>
            ) : null}
            <DataTable
              rows={q.isPending ? undefined : filtered}
              loading={q.isPending}
              columns={columns}
              getRowId={(r) => r.run_id}
              onRowClick={(r) => navigate(`/runs/${encodeURIComponent(r.run_id)}`)}
              caption="Recorded runs"
              sort={{ id: sort === "stage" ? "duration" : sort, dir }}
              onSortClick={(id) => {
                // same state as the Sort control (kept in the URL): same column flips the direction
                const key = id === "duration" ? "stage" : id;
                if (key === sort) p.set({ dir: dir === "asc" ? "desc" : "asc" });
                else p.set({ sort: key, dir: key === "run" ? "asc" : "desc" });
              }}
              empty={
                runs.length === 0 ? (
                  <EmptyState
                    compact
                    icon={Activity}
                    title="No recorded runs"
                    description="No artifacts/<run_id>/report.json with rows was found."
                  />
                ) : (
                  <EmptyState
                    compact
                    icon={Search}
                    title="No run matches"
                    description="No recorded run matches the search and filters."
                    action={
                      <Button variant="outline" size="sm" onClick={p.reset}>
                        <FilterX aria-hidden /> Clear filters
                      </Button>
                    }
                  />
                )
              }
            />
            <VerdictLegend />
          </div>
        </Panel>
      )}
    </>
  );
}
