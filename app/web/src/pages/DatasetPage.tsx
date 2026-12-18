import { Database, ExternalLink, Filter, GitBranch, Layers, ListChecks, Table2 } from "lucide-react";
import {
  BarChart,
  DataTable,
  ErrorState,
  HashChip,
  KpiCard,
  KpiGrid,
  NotAvailable,
  PageHeader,
  Panel,
  SkeletonBlock,
  SourcesFootnote,
  StatusPill,
  Term,
  WrapId,
  type Column,
} from "@/components";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { useDataset, type Dataset } from "@/lib/api";
import { formatDate, formatInt, formatPct, formatShare, isAvailable } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useSearchParams } from "react-router-dom";
import { ScanFunnel, type ScanFunnelStep } from "@/components/understanding/ScanFunnel";

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const n = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

/** Funnel keys in pipeline order, with what each counts (API key names shown in tooltips). */
const FUNNEL_STEPS: { key: string; label: string; description: string }[] = [
  {
    key: "raw_unique",
    label: "Raw unique sources",
    description: "raw_unique: distinct source files by sha256 of the raw file, across every obtained corpus.",
  },
  {
    key: "inventory",
    label: "Normalised inventory",
    description: "inventory: distinct sources after normalisation (whitespace / comment differences collapsed).",
  },
  {
    key: "scan_set",
    label: "Scan set",
    description: "scan_set: sources sampled from the inventory for compilation and scanning.",
  },
  { key: "compiled", label: "Compiled", description: "compiled: scan-set sources that compiled with a pinned solc." },
  { key: "scanned", label: "Scanned", description: "scanned: compiled sources the scanner finished on." },
  {
    key: "sources_with_findings",
    label: "Sources with findings",
    description: "sources_with_findings: scanned sources with at least one scanner finding.",
  },
];

/** Stages available per split / per solc version, in order. */
const STAGES: { key: string; label: string }[] = [
  { key: "inventory", label: "Inventory" },
  { key: "scan_set", label: "Scan set" },
  { key: "compiled", label: "Compiled" },
  { key: "scanned", label: "Scanned" },
  { key: "sources_with_findings", label: "With findings" },
  { key: "findings", label: "Findings" },
];

const SPLIT_ORDER = ["train", "validation", "test"];

const STATUS_LABEL: Record<string, string> = {
  scanned: "Scanned",
  compile_blocked: "Compile blocked",
  compile_failed: "Compile failed",
  scan_failed: "Scan failed",
  scan_timeout: "Scan timed out",
};

export default function DatasetPage() {
  const q = useDataset();
  return (
    <>
      <PageHeader
        title="Dataset"
        description="Corpus inventory, scan funnel, splits, compiler versions and source provenance, read from the funnel and corpus files."
      />
      {q.isPending ? (
        <div className="flex flex-col gap-6">
          <KpiGrid cols={4}>
            {Array.from({ length: 4 }).map((_, i) => (
              <KpiCard key={i} label="Loading" value={null} loading />
            ))}
          </KpiGrid>
          <SkeletonBlock height={360} />
          <SkeletonBlock height={320} />
        </div>
      ) : q.isError ? (
        <ErrorState title="Could not load /api/dataset" error={q.error} onRetry={() => void q.refetch()} />
      ) : (
        <DatasetContent data={q.data} />
      )}
    </>
  );
}

function DatasetContent({ data }: { data: Dataset }) {
  const funnel = (isObj(data.funnel) ? data.funnel : {}) as Obj;
  const indexStats = isObj(data.index_stats) ? (data.index_stats as Obj) : {};
  const missing = Array.isArray(data.missing) ? data.missing : [];
  const missingFor = (needle: string) => missing.filter((m) => m.includes(needle));
  const funnelMissing = missingFor("funnel");

  const st = (isObj(data.statuses) ? data.statuses : {}) as Obj;
  const fm = funnelMissing.length ? funnelMissing : missing;
  const step = (key: string, unknown?: ScanFunnelStep["unknown"]): ScanFunnelStep => {
    const d = FUNNEL_STEPS.find((f) => f.key === key)!;
    return { key, label: d.label, description: d.description, value: n(funnel[key]), unknown };
  };
  const status = (key: string, label: string, description: string) => ({ label, value: n(st[key]), description });
  const corpusSteps = [step("raw_unique"), step("inventory")];
  const scanSteps = [
    step(
      "scan_set",
      n(funnel.scan_set_without_result) !== null && n(funnel.scan_set_without_result)! > 0
        ? [
            {
              label: "Without a result",
              value: n(funnel.scan_set_without_result),
              description: "scan_set_without_result: scan-set sources with no status record at all.",
            },
          ]
        : undefined,
    ),
    step("compiled", [
      status("compile_blocked", "Compile blocked", "compile_blocked: no pinned solc could be used for the source; never compiled."),
      status("compile_failed", "Compile failed", "compile_failed: the pinned solc rejected the source; never scanned."),
    ]),
    step("scanned", [
      status("scan_failed", "Scan failed", "scan_failed: the scanner did not finish on a compiled source."),
      status("scan_timeout", "Scan timed out", "scan_timeout: the scanner hit its time limit."),
    ]),
    step("sources_with_findings"),
  ];

  return (
    <div className="flex flex-col gap-6">
      <KpiGrid cols={4} className="xl:grid-cols-2 2xl:grid-cols-4">
        <KpiCard
          label="Raw files read"
          value={n(indexStats.raw_files_read_total)}
          unit="files"
          sub="Every file read from the obtained corpora, duplicates included"
          missing={missingFor("index_stats")}
        />
        <KpiCard
          label="Raw unique sources"
          value={n(funnel.raw_unique)}
          unit="sources"
          sub="Distinct by sha256 of the raw file"
          emphasis
        />
        <KpiCard
          label="Normalised inventory"
          value={n(funnel.inventory)}
          unit="sources"
          sub={
            isAvailable(n(funnel.inventory)) && isAvailable(n(funnel.raw_unique))
              ? `${formatShare(n(funnel.inventory), n(funnel.raw_unique))} of raw unique sources`
              : undefined
          }
        />
        <KpiCard
          label="Scanner findings"
          value={n(funnel.findings)}
          unit="findings"
          sub={
            isAvailable(n(funnel.findings)) && isAvailable(n(funnel.sources_with_findings)) ? (
              <>
                Across {formatInt(n(funnel.sources_with_findings))} sources; a count of <Term k="finding">findings</Term>, not
                sources
              </>
            ) : (
              <>
                A count of <Term k="finding">findings</Term>, not sources
              </>
            )
          }
        />
      </KpiGrid>

      <Panel
        title="Scan funnel"
        icon={Filter}
        description={
          <>
            Source counts from the corpus to the sources with findings, with the share kept from the previous step. Amber dashed segments are scan-set sources without a result: unknown, not negative.
          </>
        }
        footer={<SourcesFootnote response={data} />}
      >
        <div data-tour="dataset-funnel">
        <ScanFunnel
          corpus={corpusSteps}
          scan={scanSteps}
          findings={{
            value: n(funnel.findings),
            sourcesWithFindings: n(funnel.sources_with_findings),
            description: "findings: scanner findings over all scanned sources (a count of findings, not of sources).",
          }}
          missing={fm}
        />
        </div>
        <div className="mt-6 grid grid-cols-1 gap-3 border-t border-border pt-4 text-sm text-fg-muted xl:grid-cols-2">
          <FunnelNote
            label="Scan-set sources with a status record (scanned or not)"
            value={n(funnel.results)}
            of={n(funnel.scan_set)}
            hint="results: scan-set sources with any status record. This includes sources that did not compile or scan (see Scan statuses); those have no scan result and are unknown."
          />
          <FunnelNote
            label="Scan-set sources with no status record at all"
            value={n(funnel.scan_set_without_result)}
            of={n(funnel.scan_set)}
            hint="scan_set_without_result: sources in the scan set with no status record. Their outcome is unknown."
          />
        </div>
      </Panel>

      <div className="grid grid-cols-1 gap-6 2xl:grid-cols-2">
        <SplitPanel data={data} />
        <StatusesPanel data={data} />
      </div>

      <SolcPanel data={data} />

      <ProvenancePanel data={data} />
    </div>
  );
}

function FunnelNote({ label, value, of, hint }: { label: string; value: number | null; of: number | null; hint: string }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-2 rounded-md bg-surface-2/60 px-4 py-3">
      <SimpleTooltip content={hint}>
        <span tabIndex={0} className="underline decoration-dotted decoration-fg-subtle/60 underline-offset-4">
          {label}
        </span>
      </SimpleTooltip>
      {value === null ? (
        <NotAvailable />
      ) : (
        <span className="tabular">
          <span className="text-base font-semibold text-fg">{formatInt(value)}</span>
          {of !== null ? <span className="ml-2 text-fg-subtle">{formatShare(value, of)} of scan set</span> : null}
        </span>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */

function SplitPanel({ data }: { data: Dataset }) {
  const bySplit = (isObj(data.by_split) ? data.by_split : {}) as Record<string, unknown>;
  const splits = [
    ...SPLIT_ORDER.filter((s) => s in bySplit),
    ...Object.keys(bySplit).filter((s) => !SPLIT_ORDER.includes(s)),
  ];
  return (
    <Panel
      title="Train / validation / test split"
      icon={GitBranch}
      description="Count per split at each stage. The bar and percent show the split's share of that stage's total."
      footer={<SourcesFootnote response={data} />}
      flush
    >
      {splits.length === 0 ? (
        <div className="px-6 pb-6">
          <NotAvailable label="split counts not available" missing={data.missing} />
        </div>
      ) : (
        <div className="overflow-x-auto px-6 pb-6">
          <table className="w-full min-w-[560px] border-separate border-spacing-0 text-sm">
            <caption className="sr-only">Counts per split and stage</caption>
            <thead>
              <tr>
                <th className="eyebrow border-b border-border py-2 pr-4 text-left font-semibold">Stage</th>
                {splits.map((s) => (
                  <th key={s} className="eyebrow border-b border-border px-3 py-2 text-left font-semibold">
                    {s}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {STAGES.map((st) => {
                const vals = splits.map((s) => (isObj(bySplit[s]) ? n((bySplit[s] as Obj)[st.key]) : null));
                const total = vals.every((v) => v !== null) ? vals.reduce<number>((a, b) => a + (b ?? 0), 0) : null;
                return (
                  <tr key={st.key}>
                    <th scope="row" className="whitespace-nowrap border-b border-border/60 py-2.5 pr-4 text-left font-medium text-fg-muted">
                      {st.label}
                      {st.key === "findings" ? <span className="ml-1 text-xs text-fg-subtle">(findings)</span> : null}
                    </th>
                    {vals.map((v, i) => (
                      <td key={splits[i]} className="border-b border-border/60 px-3 py-2.5 align-middle">
                        {v === null ? (
                          <NotAvailable />
                        ) : (
                          <div className="flex flex-col gap-1">
                            <div className="flex items-baseline justify-between gap-2">
                              <span className="tabular font-medium text-fg">{formatInt(v)}</span>
                              <span className="tabular text-xs text-fg-subtle">
                                {total ? formatPct(v / total) : ""}
                              </span>
                            </div>
                            <div className="h-1.5 rounded-full bg-surface-2" aria-hidden>
                              <div
                                className="h-full rounded-full bg-accent"
                                style={{ width: total ? `${Math.max(1, (v / total) * 100)}%` : 0 }}
                              />
                            </div>
                          </div>
                        )}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

/* ------------------------------------------------------------------ */

function StatusesPanel({ data }: { data: Dataset }) {
  const statuses = (isObj(data.statuses) ? data.statuses : {}) as Record<string, unknown>;
  const entries = Object.entries(statuses)
    .map(([k, v]) => ({ key: k, value: n(v) }))
    .sort((a, b) => (a.key === "scanned" ? -1 : b.key === "scanned" ? 1 : (b.value ?? -1) - (a.value ?? -1)));
  const total = entries.reduce((a, e) => a + (e.value ?? 0), 0);
  const max = Math.max(0, ...entries.map((e) => e.value ?? 0));
  return (
    <Panel
      title="Scan statuses"
      icon={ListChecks}
      description="Final status of each scan-set source. Sources that did not compile or scan were never examined: their result is unknown, not negative."
      footer={<SourcesFootnote response={data} />}
    >
      {entries.length === 0 ? (
        <NotAvailable label="statuses not available" missing={data.missing} />
      ) : (
        <ul className="flex flex-col gap-3">
          {entries.map((e) => {
            const ok = e.key === "scanned";
            return (
              <li key={e.key} className="grid grid-cols-[minmax(140px,180px)_1fr_auto] items-center gap-4">
                <span className="flex min-w-0 items-center gap-2">
                  <StatusPill
                    status={ok ? "ok" : "failed"}
                    label={STATUS_LABEL[e.key] ?? e.key.replace(/_/g, " ")}
                    tone={ok ? "accent" : "unknown"}
                  />
                </span>
                <div className="relative h-6 min-w-0 rounded-sm bg-surface-2">
                  {e.value !== null && max > 0 ? (
                    <div
                      className={cn(
                        "h-full rounded-r-[4px]",
                        ok ? "bg-accent" : "border border-dashed border-unknown/80 bg-unknown/20",
                      )}
                      style={{ width: `${Math.max(0.8, (e.value / max) * 100)}%` }}
                    />
                  ) : null}
                </div>
                <div className="flex min-w-[140px] items-baseline justify-end gap-2">
                  {e.value === null ? (
                    <NotAvailable />
                  ) : (
                    <>
                      <span className="tabular font-semibold text-fg">{formatInt(e.value)}</span>
                      <span className="tabular w-14 text-right text-sm text-fg-subtle">{formatShare(e.value, total)}</span>
                    </>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {entries.length ? (
        <p className="mt-4 measure text-base text-fg-muted">
          Amber rows (compile blocked, compile failed, scan failed, scan timed out) carry no scan result. They are not
          counted as sources without issues.
        </p>
      ) : null}
    </Panel>
  );
}

/* ------------------------------------------------------------------ */

function SolcPanel({ data }: { data: Dataset }) {
  const bySolc = (isObj(data.by_solc) ? data.by_solc : {}) as Record<string, unknown>;
  const [params, setParams] = useSearchParams();
  const stageParam = params.get("stage");
  const stage = STAGES.some((s) => s.key === stageParam) ? stageParam! : "scan_set";
  const setStage = (v: string) =>
    setParams(
      (p) => {
        const next = new URLSearchParams(p);
        if (v === "scan_set") next.delete("stage");
        else next.set("stage", v);
        return next;
      },
      { replace: true },
    );
  const versions = Object.keys(bySolc).sort((a, b) => {
    if (a === "unknown") return 1;
    if (b === "unknown") return -1;
    const [a1, a2] = a.split(".").map(Number);
    const [b1, b2] = b.split(".").map(Number);
    return (a1 ?? 0) - (b1 ?? 0) || (a2 ?? 0) - (b2 ?? 0);
  });
  const rows = versions.map((v) => ({
    label: v === "unknown" ? "unknown" : `${v}.x`,
    value: isObj(bySolc[v]) ? n((bySolc[v] as Obj)[stage]) : null,
    muted: v === "unknown",
    note: v === "unknown" ? "Compiler version could not be determined from the source" : undefined,
  }));
  const stageLabel = STAGES.find((s) => s.key === stage)?.label ?? stage;
  const unitLabel = stage === "findings" ? "Findings" : "Sources";
  return (
    <Panel
      title="Compiler version (solc major.minor)"
      icon={Layers}
      description="Count per declared version line of solc, the Solidity compiler. The slate bar is sources whose version could not be determined (unknown, not excluded)."
      actions={
        <Tabs value={stage} onValueChange={setStage}>
          <TabsList aria-label="Stage">
            {STAGES.map((s) => (
              <TabsTrigger aria-controls={undefined} key={s.key} value={s.key}>
                {s.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      }
      footer={<SourcesFootnote response={data} />}
    >
      {rows.length === 0 ? (
        <NotAvailable label="solc versions not available" missing={data.missing} />
      ) : (
        <>
          <BarChart
            data={rows}
            height={300}
            valueLabel={unitLabel}
            ariaLabel={`${unitLabel} per solc version at stage ${stageLabel}`}
          />
          <details className="mt-3 text-sm">
            <summary className="cursor-pointer text-fg-subtle hover:text-fg">Table view</summary>
            <div className="mt-2 overflow-x-auto">
              <table className="w-full min-w-[640px] text-sm">
                <thead>
                  <tr className="text-left">
                    <th className="eyebrow py-1.5 pr-3">solc</th>
                    {STAGES.map((s) => (
                      <th key={s.key} className="eyebrow py-1.5 pr-3 text-right">
                        {s.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {versions.map((v) => (
                    <tr key={v} className="border-t border-border/60">
                      <td className="py-1.5 pr-3 font-mono">{v}</td>
                      {STAGES.map((s) => (
                        <td key={s.key} className="tabular py-1.5 pr-3 text-right text-fg-muted">
                          {isObj(bySolc[v]) ? formatInt(n((bySolc[v] as Obj)[s.key])) : "not available"}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </Panel>
  );
}

/* ------------------------------------------------------------------ */

interface SourceRow {
  name: string;
  repo: string | null;
  revision: string | null;
  url: string | null;
  licence: string | null;
  download_date: string | null;
  status: string | null;
  reason: string | null;
  count: number | null;
  raw_files_read: number | null;
  unique_raw: number | null;
}

function sourceRows(data: Dataset): SourceRow[] {
  const list = Array.isArray((data as Obj).sources_list)
    ? ((data as Obj).sources_list as unknown[])
    : Array.isArray(data.provenance)
      ? data.provenance
      : Array.isArray(data.sources)
        ? data.sources.filter(isObj)
        : [];
  return list.filter(isObj).map((s) => ({
    name: String(s.name ?? "unnamed"),
    repo: typeof s.repo === "string" ? s.repo : null,
    revision: typeof s.revision === "string" ? s.revision : null,
    url: typeof s.url === "string" ? s.url : null,
    licence: typeof s.licence === "string" ? s.licence : null,
    download_date: typeof s.download_date === "string" ? s.download_date : null,
    status: typeof s.status === "string" ? s.status : null,
    reason: typeof s.reason === "string" ? s.reason : null,
    count: n(s.count),
    raw_files_read: n(s.raw_files_read),
    unique_raw: n(s.unique_raw),
  }));
}

const isObtained = (r: SourceRow) => r.status === "ok";

function ProvenancePanel({ data }: { data: Dataset }) {
  const rows = sourceRows(data);
  const obtained = rows.filter(isObtained).length;
  const columns: Column<SourceRow>[] = [
    {
      id: "name",
      header: "Source",
      accessor: (r) => r.name,
      cell: (r) => (
        <div className="flex min-w-[170px] max-w-[260px] flex-col">
          {r.url ? (
            <a
              href={r.url}
              target="_blank"
              rel="noreferrer noopener"
              title={r.url}
              className="inline-flex items-center gap-1 font-medium text-fg hover:text-accent hover:underline"
            >
              {r.name}
              <ExternalLink className="h-3.5 w-3.5 shrink-0 text-accent" aria-hidden />
            </a>
          ) : (
            <span className="font-medium text-fg">{r.name}</span>
          )}
          {r.repo ? <WrapId value={r.repo} className="text-xs text-fg-subtle" /> : null}
        </div>
      ),
    },
    {
      id: "status",
      header: "Status",
      accessor: (r) => r.status,
      cell: (r) => {
        const pill = (
          <StatusPill
            status={isObtained(r) ? "ok" : r.status}
            label={isObtained(r) ? "obtained" : (r.status ?? "unknown")}
            tone={isObtained(r) ? "accent" : "unknown"}
          />
        );
        return r.reason ? (
          <SimpleTooltip content={<span className="block max-w-md">{r.reason}</span>}>
            <span tabIndex={0} className="inline-flex rounded-full">
              {pill}
            </span>
          </SimpleTooltip>
        ) : (
          pill
        );
      },
    },
    {
      id: "files",
      header: "Files read",
      align: "right",
      accessor: (r) => (isObtained(r) ? (r.raw_files_read ?? r.count) : null),
      cell: (r) =>
        isObtained(r) ? (
          <span className="tabular">{formatInt(r.raw_files_read ?? r.count)}</span>
        ) : (
          <NotAvailable label="not obtained" className="whitespace-nowrap" />
        ),
    },
    {
      id: "unique",
      header: "Unique raw",
      align: "right",
      accessor: (r) => (isObtained(r) ? r.unique_raw : null),
      cell: (r) =>
        isObtained(r) && r.unique_raw !== null ? (
          <span className="tabular">{formatInt(r.unique_raw)}</span>
        ) : (
          <NotAvailable label={isObtained(r) ? "not available" : "not obtained"} className="whitespace-nowrap" />
        ),
    },
  ];
  return (
    <Panel
      title="Sources and provenance"
      icon={Table2}
      description={
        rows.length
          ? `${formatInt(obtained)} of ${formatInt(rows.length)} listed corpora were obtained. A corpus that was not obtained contributes no files; its size is unknown, not zero. Hover a status for the recorded reason; expand a row for revision, licence and download date.`
          : "Corpus provenance as recorded at download time."
      }
      footer={<SourcesFootnote response={data} />}
    >
      <DataTable
        rows={rows}
        columns={columns}
        getRowId={(r) => r.name}
        initialSort={{ id: "files", dir: "desc" }}
        caption="Corpus sources and provenance"
        detailLabel="Show revision, licence and download date"
        renderDetail={(r) => (
          <dl className="grid grid-cols-1 gap-x-8 gap-y-2 text-sm md:grid-cols-[auto_1fr]">
            <dt className="text-fg-subtle">Revision</dt>
            <dd className="min-w-0">{r.revision ? <HashChip value={r.revision} head={10} tail={0} /> : <NotAvailable />}</dd>
            <dt className="text-fg-subtle">Licence</dt>
            <dd className="measure min-w-0 text-fg-muted">{r.licence ?? <NotAvailable />}</dd>
            <dt className="text-fg-subtle">Downloaded</dt>
            <dd className="text-fg-muted">
              {r.download_date ? formatDate(r.download_date, { dateOnly: true }) : "download date not recorded"}
            </dd>
            {r.url ? (
              <>
                <dt className="text-fg-subtle">URL</dt>
                <dd className="min-w-0">
                  <WrapId value={r.url} className="text-xs text-fg-muted" />
                </dd>
              </>
            ) : null}
          </dl>
        )}
        empty={<NotAvailable label="provenance not available" missing={data.missing} />}
      />
      {rows.length === 0 ? null : (
        <p className="mt-3 flex items-center gap-2 text-base text-fg-muted">
          <Database className="h-4 w-4" aria-hidden />
          Files read include duplicates; the funnel above starts from raw unique sources across all corpora.
        </p>
      )}
    </Panel>
  );
}
