import * as React from "react";
import { Link, useNavigate } from "react-router-dom";
import { Activity, Search } from "lucide-react";
import {
  DataTable,
  EmptyState,
  ErrorState,
  PageHeader,
  Panel,

  StatusPill,
  VerdictBadge,
  VerdictLegend,
  type Column,
  WrapId,
} from "@/components";
import { Input } from "@/components/ui/input";
import { useRuns, type RunSummary } from "@/lib/api";
import { formatDate, formatInt, formatMs, formatRelative } from "@/lib/format";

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

export default function RunsPage() {
  const q = useRuns();
  const navigate = useNavigate();
  const [query, setQuery] = React.useState("");
  const runs = React.useMemo(() => {
    const raw: unknown = q.data;
    if (Array.isArray(raw)) return raw as RunSummary[];
    if (raw && typeof raw === "object" && Array.isArray((raw as { runs?: unknown }).runs))
      return (raw as { runs: RunSummary[] }).runs;
    return [];
  }, [q.data]);
  const filtered = runs.filter((r) => {
    if (!query) return true;
    const s = query.toLowerCase();
    return [r.run_id, r.contract_path, r.model, r.provider].some((v) => typeof v === "string" && v.toLowerCase().includes(s));
  });

  const columns: Column<RunSummary>[] = [
    {
      id: "run",
      header: "Run",
      accessor: (r) => r.run_id,
      cell: (r) => (
        <div className="flex flex-col gap-0.5">
          <Link
            to={`/runs/${encodeURIComponent(r.run_id)}`}
            onClick={(e) => e.stopPropagation()}
            className="whitespace-nowrap font-mono text-[length:calc(13.5px+var(--fs-bump))] text-accent hover:underline"
          >
            {r.run_id}
          </Link>
          <span className="whitespace-nowrap font-mono text-xs text-fg-subtle">
            {r.model ?? "model not available"}
            {typeof r.provider === "string" ? ` · ${r.provider}` : ""}
          </span>
        </div>
      ),
    },
    {
      id: "date",
      header: "Written",
      accessor: (r) => r.written_at,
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
      accessor: (r) => r.contract_path,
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
      accessor: (r) => (typeof r.findings === "number" ? r.findings : null),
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
      accessor: (r) => r.stage_ms_total,
      cell: (r) => {
        const problem = stageProblem(r);
        return (
          <div className="flex flex-col items-end gap-1 whitespace-nowrap">
            <span className="tabular">{formatMs(r.stage_ms_total)}</span>
            {r.console === true && !r.has_report ? <StatusPill status="running" label="in progress" /> : null}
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
        description="Recorded pipeline runs. Open one for its stages, findings, attempts, evidence manifests and registry records."
      />
      {q.isError ? (
        <ErrorState title="Could not load /api/runs" error={q.error} onRetry={() => void q.refetch()} />
      ) : (
        <Panel
          title="Recorded runs"
          icon={Activity}
          description="Every artifacts/<run_id>/report.json with rows, newest first. Outcomes count findings per verdict; unknown covers not tested, not testable, failed and timed-out findings."
        >
          <div className="flex flex-col gap-4">
            <DataTable
              rows={q.isPending ? undefined : filtered}
              loading={q.isPending}
              columns={columns}
              getRowId={(r) => r.run_id}
              initialSort={{ id: "date", dir: "desc" }}
              onRowClick={(r) => navigate(`/runs/${encodeURIComponent(r.run_id)}`)}
              caption="Recorded runs"
              empty={
                runs.length === 0 ? (
                  <EmptyState
                    compact
                    icon={Activity}
                    title="No recorded runs"
                    description="No artifacts/<run_id>/report.json with rows was found."
                  />
                ) : (
                  <EmptyState compact icon={Search} title="No run matches" description="Change the search text." />
                )
              }
              filter={
                <>
                  <div className="relative w-80">
                    <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-subtle" aria-hidden />
                    <Input
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                      placeholder="Search run id, contract, model"
                      aria-label="Search runs"
                      className="h-9 pl-9 text-sm"
                    />
                  </div>
                  {!q.isPending ? (
                    <span className="ml-auto text-sm text-fg-subtle">
                      {formatInt(filtered.length)} of {formatInt(runs.length)} runs
                    </span>
                  ) : null}
                </>
              }
            />
            <VerdictLegend />
          </div>
        </Panel>
      )}
    </>
  );
}
