import * as React from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  ClipboardPaste,
  FastForward,
  FileUp,
  FlaskConical,
  History,
  ListChecks,
  Loader2,
  Pause,
  Play,
  PlayCircle,
  Radio,
  RotateCcw,
  ScanSearch,
  Square,
  TriangleAlert,
  Upload,
} from "lucide-react";
import { EmptyState, ErrorState, PageHeader, Panel, SkeletonBlock, SourcesFootnote, Term, WrapId } from "@/components";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { AttemptList, ElapsedClock, StageTimeline } from "@/components/console/StageTimeline";
import { RunResults } from "@/components/console/RunResults";
import {
  ApiError,
  apiErrorBody,
  useAvailableModels,
  useCancelAudit,
  usePreflight,
  useDemoContracts,
  useEventStream,
  useReplay,
  useReplayPlayer,
  useRuns,
  useStageEstimates,
  useStartAudit,
  type AuditRequest,
  type AuditStarted,
  type DemoContract,
  type EventStreamState,
  type ReplaySpeed,
  type RunSummary,
} from "@/lib/api";
import { formatBytes, formatDate, formatInt, formatMs } from "@/lib/format";
import { foldEvents, modelChoicesOf, defaultReplayRun, earlierRunNote, rerunParts } from "@/lib/run";
import { cn } from "@/lib/utils";
import { ContractSummary, SourceIssues } from "@/components/audit/ContractSummary";
import { PreflightGate, preflightBlocks } from "@/components/audit/PreflightGate";
import { checkSource, MAX_SOURCE_BYTES } from "@/components/audit/validation";

type Mode = "audit" | "replay";

/* ------------------------------------------------------------------ */
/* Input panel                                                          */
/* ------------------------------------------------------------------ */

type SourceTab = "file" | "paste" | "demo";

interface InputState {
  tab: SourceTab;
  file: { name: string; text: string; bytes: number } | null;
  pasteName: string;
  pasteText: string;
  demoId: string | null;
  topK: string;
  provider: string;
  model: string;
}

function DropZone({ value, onFile }: { value: InputState["file"]; onFile: (f: File) => void }) {
  const [over, setOver] = React.useState(false);
  const inputRef = React.useRef<HTMLInputElement>(null);
  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        const f = e.dataTransfer.files?.[0];
        if (f) onFile(f);
      }}
      className={cn(
        "flex flex-col items-center justify-center gap-3 rounded-card border border-dashed px-6 py-8 text-center transition-colors",
        over ? "border-accent bg-accent/5" : "border-border-strong bg-surface-2/40",
      )}
    >
      <Upload className="h-7 w-7 text-fg-subtle" aria-hidden />
      {value ? (
        <div className="flex flex-col gap-0.5">
          <span className="font-mono text-sm text-fg">{value.name}</span>
          <span className="text-xs text-fg-subtle">
            {formatBytes(value.bytes)} · {formatInt(value.text.split("\n").length)} lines
          </span>
        </div>
      ) : (
        <p className="text-sm text-fg-muted">Drop a Solidity file here (.sol, at most 200 KB)</p>
      )}
      <Button type="button" size="sm" variant="outline" onClick={() => inputRef.current?.click()}>
        <FileUp aria-hidden />
        {value ? "Choose another file" : "Choose a file"}
      </Button>
      <input
        ref={inputRef}
        type="file"
        accept=".sol"
        className="sr-only"
        aria-label="Solidity source file"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onFile(f);
          e.target.value = "";
        }}
      />
    </div>
  );
}

function DemoList({ demos, value, onChange }: { demos: DemoContract[]; value: string | null; onChange: (id: string) => void }) {
  return (
    <div role="radiogroup" aria-label="Demo contracts" className="flex max-h-[340px] flex-col gap-2 overflow-y-auto pr-1">
      {demos.map((d) => {
        const sel = d.id === value;
        const rp = rerunParts(d);
        const line = rp?.full ?? null;
        const earlier = earlierRunNote(d);
        const second = line ?? d.expected_note ?? d.path;
        return (
          <button
            key={d.id}
            type="button"
            role="radio"
            aria-checked={sel}
            onClick={() => onChange(d.id)}
            title={[d.path, line, earlier].filter(Boolean).join("\n")}
            className={cn(
              "flex min-w-0 flex-col gap-1 rounded-md border px-3 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
              sel ? "border-accent/60 bg-accent/10" : "border-border bg-surface-2/50 hover:bg-surface-3",
            )}
          >
            <span className="flex min-w-0 flex-wrap items-center justify-between gap-x-2 gap-y-1">
              {/* the label wraps (never truncates): "(faulty fixture)" / "(patched fixture)" must stay visible */}
              <span className={cn("min-w-0 break-words text-sm font-semibold", sel ? "text-accent" : "text-fg")}>{d.label}</span>
              <span className="flex shrink-0 items-center gap-1.5">
                {earlier ? (
                  <span className="rounded-sm border border-border px-1 text-xs leading-4 text-fg-subtle" aria-label={earlier}>
                    earlier run
                  </span>
                ) : null}
                {d.class ? <span className="rounded-sm bg-surface-3 px-1.5 text-xs text-fg-muted">{d.class}</span> : null}
              </span>
            </span>
            {(() => {
              // Keep the outcome visible at any width; the re-run id truncates first. Full line in the title.
              return (
                <span
                  className={cn("flex min-w-0 items-baseline gap-1 text-xs", rp?.outcome ? "text-fg-muted" : "text-fg-subtle")}
                  data-testid="demo-rerun-line"
                  aria-label={second ?? undefined}
                  title={rp?.codes ? `Recorded codes: ${rp.codes}` : undefined}
                >
                  {rp?.outcome ? (
                    <>
                      <span className="shrink-0 font-medium text-fg">{rp.outcome}</span>
                      <span className="min-w-0 truncate text-fg-subtle">· Reference re-run {rp.runId}</span>
                    </>
                  ) : (
                    <span className="min-w-0 truncate">{second}</span>
                  )}
                </span>
              );
            })()}
          </button>
        );
      })}
    </div>
  );
}

function AuditInput({
  onStarted,
  busy,
  onReplay,
}: {
  onStarted: (r: AuditStarted, req: AuditRequest) => void;
  busy: boolean;
  onReplay: (runId: string | null) => void;
}) {
  const demos = useDemoContracts();
  const avail = useAvailableModels();
  const start = useStartAudit();
  const models = modelChoicesOf(avail.data);
  const [s, setS] = React.useState<InputState>({
    tab: "demo",
    file: null,
    pasteName: "Contract.sol",
    pasteText: "",
    demoId: null,
    topK: "",
    provider: "",
    model: "",
  });
  const set = (p: Partial<InputState>) => setS((prev) => ({ ...prev, ...p }));

  // Defaults from the API once loaded.
  React.useEffect(() => {
    if (!s.demoId && demos.data?.length) set({ demoId: demos.data[0].id });
  }, [demos.data]); // eslint-disable-line react-hooks/exhaustive-deps
  React.useEffect(() => {
    if (!avail.data) return;
    const provider = s.provider || models.defaultProvider || "";
    const def = models.choices.find((c) => c.provider === provider && c.isDefault) ?? models.choices.find((c) => c.provider === provider);
    setS((prev) => ({
      ...prev,
      provider,
      model: prev.model || def?.model || "",
      topK: prev.topK || (models.topKDefault !== null ? String(models.topKDefault) : ""),
    }));
  }, [avail.data]); // eslint-disable-line react-hooks/exhaustive-deps

  // Service checks for the chosen model (Ollama must list it); ok === null is "not checked" and never blocks.
  const preflight = usePreflight(s.provider === "ollama" && s.model ? s.model : undefined);
  const blocks = preflightBlocks(preflight.data, s.provider);
  const providerModels = models.choices.filter((c) => c.provider === s.provider);
  const topK = Number(s.topK);
  const topKValid = Number.isInteger(topK) && topK >= 1 && topK <= 50;
  // Inline checks before any request: .sol name, at most 200 KB, not empty; the detected pragma is shown.
  const fileCheck = s.file ? checkSource(s.file.name, s.file.text, s.file.bytes) : null;
  const pasteCheck = s.pasteText.length > 0 ? checkSource(s.pasteName, s.pasteText) : null;
  const srcCheck = s.tab === "file" ? fileCheck : s.tab === "paste" ? pasteCheck : null;
  const demo = demos.data?.find((d) => d.id === s.demoId) ?? null;
  const sourceReady = s.tab === "demo" ? !!demo : !!srcCheck && srcCheck.errors.length === 0;
  // 409 from POST /api/audit, or a run this server reports as active: one real run at a time.
  const conflict = start.error instanceof ApiError && start.error.status === 409 ? apiErrorBody<{ active_run_id?: string }>(start.error) : null;
  const activeRunId = conflict?.active_run_id ?? preflight.data?.active_run_id ?? null;
  const canRun = sourceReady && topKValid && !!s.provider && !busy && !start.isPending && !activeRunId && blocks.length === 0;
  const disabledReason = busy || start.isPending || activeRunId
    ? null
    : blocks.length
    ? "Run is disabled until the services below are available."
    : !sourceReady
    ? s.tab === "demo"
      ? "Choose a demo contract."
      : srcCheck
      ? "Fix the problems with the source above."
      : s.tab === "file"
      ? "Drop or choose a .sol file."
      : "Paste the Solidity source."
    : !topKValid
    ? "Top-k must be a whole number from 1 to 50."
    : !s.provider
    ? "Choose a provider."
    : null;

  const run = () => {
    const req: AuditRequest = { top_k: topK, provider: s.provider, model: s.model };
    if (s.tab === "demo") req.contract_id = s.demoId!;
    else if (s.tab === "file") {
      req.source_text = s.file!.text;
      req.filename = s.file!.name;
    } else {
      req.source_text = s.pasteText;
      req.filename = s.pasteName;
    }
    start.mutate(req, { onSuccess: (r) => onStarted(r, req) });
  };

  // 503 from POST /api/audit: a service the real pipeline needs (Ollama, Docker) is not available.
  const unavailable =
    start.error instanceof ApiError && start.error.status === 503
      ? (() => {
          try {
            const b = JSON.parse(start.error.body) as {
              error?: string;
              missing?: { component: string; detail: string }[];
              replay_run_id?: string | null;
            };
            return Array.isArray(b.missing) ? b : null;
          } catch {
            return null;
          }
        })()
      : null;
  const startError = unavailable || conflict
    ? null
    : start.error
    ? start.error instanceof ApiError
      ? (() => {
          try {
            const b = JSON.parse(start.error.body) as { error?: string; detail?: string };
            return b.error ?? b.detail ?? start.error.message;
          } catch {
            return start.error.message;
          }
        })()
      : start.error.message
    : null;

  return (
    <div className="flex flex-col gap-5">
      <Tabs value={s.tab} onValueChange={(v) => set({ tab: v as SourceTab })}>
        <TabsList className="w-full">
          <TabsTrigger value="file" className="flex-1 px-2">
            <FileUp className="hidden h-4 w-4 2xl:block" aria-hidden />
            Drop file
          </TabsTrigger>
          <TabsTrigger value="paste" className="flex-1 px-2">
            <ClipboardPaste className="hidden h-4 w-4 2xl:block" aria-hidden />
            Paste source
          </TabsTrigger>
          <TabsTrigger value="demo" className="flex-1 px-2">
            <FlaskConical className="hidden h-4 w-4 2xl:block" aria-hidden />
            Demo contract
          </TabsTrigger>
        </TabsList>
        <TabsContent value="file">
          <DropZone
            value={s.file}
            onFile={async (f) => {
              // Far over the limit: do not read it; the size check rejects it anyway.
              const text = f.size <= MAX_SOURCE_BYTES * 8 ? await f.text() : "";
              set({ file: { name: f.name, text, bytes: f.size } });
            }}
          />
          <div className="mt-2">
            <SourceIssues check={fileCheck} />
          </div>
        </TabsContent>
        <TabsContent value="paste" className="flex flex-col gap-2">
          <label className="flex flex-col gap-1 text-sm text-fg-muted">
            File name
            <Input value={s.pasteName} onChange={(e) => set({ pasteName: e.target.value })} className="font-mono" />
          </label>
          <label className="flex flex-col gap-1 text-sm text-fg-muted">
            Solidity source
            <Textarea
              value={s.pasteText}
              onChange={(e) => set({ pasteText: e.target.value })}
              rows={9}
              spellCheck={false}
              placeholder="pragma solidity ^0.8.0; ..."
              className="font-mono text-sm"
            />
          </label>
          <SourceIssues check={pasteCheck} />
        </TabsContent>
        <TabsContent value="demo">
          {demos.isPending ? (
            <SkeletonBlock lines={4} />
          ) : demos.isError ? (
            <ErrorState compact error={demos.error} onRetry={() => void demos.refetch()} />
          ) : !demos.data?.length ? (
            <EmptyState compact title="No demo contracts" description="No validated case fixture or docs/demo contract was found." />
          ) : (
            <DemoList demos={demos.data} value={s.demoId} onChange={(id) => set({ demoId: id })} />
          )}
        </TabsContent>
      </Tabs>

      {s.tab === "demo" ? (
        demo ? <ContractSummary kind="demo" demo={demo} /> : null
      ) : srcCheck ? (
        <ContractSummary kind="source" name={s.tab === "file" ? s.file?.name ?? "" : s.pasteName} check={srcCheck} />
      ) : (
        <ContractSummary kind="none" reason={s.tab === "file" ? "No file chosen yet." : "No source pasted yet."} />
      )}

      <div className="grid grid-cols-[96px_minmax(0,1fr)] gap-3 2xl:grid-cols-[88px_minmax(0,0.8fr)_minmax(0,1.7fr)]">
        <label className="flex flex-col gap-1 text-sm text-fg-muted">
          <Term k="top_k">Top-k</Term>
          <Input
            type="number"
            min={1}
            max={50}
            inputMode="numeric"
            value={s.topK}
            onChange={(e) => set({ topK: e.target.value })}
            aria-invalid={!topKValid}
            className="tabular font-mono"
          />
        </label>
        <div className="flex min-w-0 flex-col gap-1 text-sm text-fg-muted">
          <span id="provider-label">Provider</span>
          <Select
            value={s.provider}
            onValueChange={(v) => {
              const def = models.choices.find((c) => c.provider === v && c.isDefault) ?? models.choices.find((c) => c.provider === v);
              set({ provider: v, model: def?.model ?? "" });
            }}
          >
            <SelectTrigger aria-labelledby="provider-label">
              <SelectValue placeholder={avail.isPending ? "loading" : "choose"} />
            </SelectTrigger>
            <SelectContent>
              {models.providers.map((p) => (
                <SelectItem key={p} value={p}>
                  {p}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="col-span-2 flex min-w-0 flex-col gap-1 text-sm text-fg-muted 2xl:col-span-1">
          <span id="model-label">Model</span>
          <Select value={s.model || "__default"} onValueChange={(v) => set({ model: v === "__default" ? "" : v })}>
            <SelectTrigger aria-labelledby="model-label" className="font-mono">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="__default">pipeline default</SelectItem>
              {providerModels.map((c) => (
                <SelectItem key={c.model} value={c.model} className="font-mono">
                  {c.model}
                  {c.isDefault ? " (default)" : ""}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>
      {!topKValid && s.topK !== "" ? <p className="-mt-3 text-sm text-unknown-fg">Top-k must be a whole number from 1 to 50.</p> : null}
      {avail.data?.note ? <p className="-mt-2 text-xs text-fg-subtle">{avail.data.note}</p> : null}

      <div className="flex flex-col gap-2">
        <Button size="lg" disabled={!canRun} onClick={run}>
          {start.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <ScanSearch aria-hidden />}
          {busy ? "A run is in progress" : "Run audit"}
        </Button>
        {disabledReason ? (
          <p className="text-sm text-fg-subtle" data-testid="run-disabled-reason">
            {disabledReason}
          </p>
        ) : null}
        <PreflightGate blocks={blocks} onReplay={() => onReplay(null)} />
        <p className="help-text measure text-sm text-fg-muted">
          Starts the real pipeline on this machine (scanner, ranking model, generation model, verifier). A run can take several minutes.
        </p>
        {activeRunId && !busy ? (
          <div role="status" className="flex flex-col gap-1 rounded-md border border-accent/40 bg-accent/5 px-4 py-3" data-testid="run-in-progress">
            <p className="text-base font-semibold text-fg">A run is in progress</p>
            <p className="text-sm text-fg-muted">
              One run at a time.{" "}
              <Link to={`/audit?run=${encodeURIComponent(activeRunId)}`} className="font-mono text-accent underline-offset-2 hover:underline">
                Open {activeRunId}
              </Link>
            </p>
          </div>
        ) : null}
        {unavailable ? (
          <div role="alert" className="flex flex-col gap-3 rounded-md border border-dashed border-unknown/60 bg-unknown/5 px-4 py-3">
            <p className="flex items-start gap-2 text-base font-semibold text-unknown-fg">
              <TriangleAlert className="mt-1 h-4 w-4 shrink-0" aria-hidden />
              {unavailable.error ?? "The audit was not started: a required service is not available."}
            </p>
            <ul className="flex flex-col gap-1 pl-6 text-sm text-fg">
              {(unavailable.missing ?? []).map((m) => (
                <li key={m.component}>
                  <span className="font-semibold">{m.component}:</span> <span className="text-fg-muted">{m.detail}</span>
                </li>
              ))}
            </ul>
            <p className="measure text-base text-fg-muted">No run was started and nothing was recorded. You can show a recorded run instead (labelled as a replay).</p>
            <div>
              <Button size="sm" variant="secondary" onClick={() => onReplay(unavailable.replay_run_id ?? null)}>
                <History aria-hidden />
                Replay a recorded run
              </Button>
            </div>
          </div>
        ) : null}
        {startError ? (
          <p role="alert" className="flex items-start gap-2 text-sm text-unknown-fg">
            <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            Could not start: {startError}
          </p>
        ) : null}
      </div>
    </div>
  );
}

/** Marker for a run whose child used the stub pipeline: its stages and outcomes are not real results. */
function StubMarker() {
  return (
    <span
      className="inline-flex shrink-0 items-center gap-1.5 rounded-sm border border-dashed border-unknown px-2 py-0.5 text-xs font-semibold uppercase tracking-wide text-unknown-fg"
      title="Started with AMASCA_CONSOLE_STUB=1: stub stages, no scanner, model or verifier ran. Outcomes are not real results."
    >
      <FlaskConical className="h-3.5 w-3.5" aria-hidden />
      Stub run
    </span>
  );
}

/* ------------------------------------------------------------------ */
/* Replay                                                               */
/* ------------------------------------------------------------------ */

function RunPicker({ runs, value, onChange }: { runs: RunSummary[]; value: string; onChange: (id: string) => void }) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger aria-label="Recorded run" className="font-mono">
        <SelectValue placeholder="choose a recorded run" />
      </SelectTrigger>
      <SelectContent>
        {runs
          .filter((r) => r.has_report)
          .map((r) => (
            <SelectItem key={r.run_id} value={r.run_id} className="font-mono">
              {r.run_id}
              {(r.verdict_counts?.CONFIRMED ?? 0) > 0 ? "  · Confirmed" : ""}
            </SelectItem>
          ))}
      </SelectContent>
    </Select>
  );
}

/**
 * While the sticky replay bar is shown, publish its bottom edge as --sticky-offset (used as scroll-padding-top on
 * <html>), so anything scrolled into view lands below the bar instead of under it.
 */
function useStickyOffset<T extends HTMLElement>() {
  const ref = React.useRef<T | null>(null);
  React.useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const root = document.documentElement;
    const set = () => root.style.setProperty("--sticky-offset", `${64 + el.offsetHeight + 16}px`);
    set();
    const ro = new ResizeObserver(set);
    ro.observe(el);
    return () => {
      ro.disconnect();
      root.style.removeProperty("--sticky-offset");
    };
  }, []);
  return ref;
}

function ReplayBanner({
  runId,
  recordedAt,
  stub,
  player,
}: {
  runId: string;
  recordedAt: string | null | undefined;
  stub: boolean;
  player: ReturnType<typeof useReplayPlayer>;
}) {
  const pct = player.totalMs > 0 ? Math.min(100, (player.elapsedMs / player.totalMs) * 100) : player.finished ? 100 : 0;
  const bannerRef = useStickyOffset<HTMLDivElement>();
  return (
    <div ref={bannerRef} data-tour="replay-banner" className="sticky top-16 z-10 -mx-1 rounded-card border border-accent/50 bg-surface/95 px-5 py-3 shadow-glow backdrop-blur">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent/15 text-accent">
            <History className="h-5 w-5" aria-hidden />
          </span>
          <div className="min-w-0">
            <div className="flex min-w-0 items-center gap-3">
              <span className="truncate text-base font-semibold text-fg">
                Replay of <span className="font-mono text-accent">{runId}</span>
              </span>
              {stub ? <StubMarker /> : null}
            </div>
            <div className="text-xs text-fg-muted">
              Recorded {formatDate(recordedAt)} · played back with its original stage timings, not a new run
            </div>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <ElapsedClock ms={player.elapsedMs} label="t" />
          <span className="text-sm text-fg-subtle">/ {formatMs(player.totalMs)}</span>
          <Button size="sm" variant="outline" onClick={player.toggle} aria-label={player.playing ? "Pause" : "Play"}>
            {player.playing ? <Pause aria-hidden /> : <Play aria-hidden />}
            {player.playing ? "Pause" : player.finished ? "Play again" : "Play"}
          </Button>
          <div className="flex rounded-md border border-border-strong p-0.5" role="group" aria-label="Playback speed" data-tour="replay-speed">
            {([1, 2, 4] as ReplaySpeed[]).map((sp) => (
              <button
                key={sp}
                type="button"
                aria-pressed={player.speed === sp}
                onClick={() => player.setSpeed(sp)}
                className={cn(
                  "h-7 rounded-sm px-2 text-xs font-semibold tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                  player.speed === sp ? "bg-accent/15 text-accent" : "text-fg-muted hover:text-fg",
                )}
              >
                {sp}x
              </button>
            ))}
          </div>
          <Button size="icon-sm" variant="ghost" onClick={player.restart} aria-label="Restart replay">
            <RotateCcw aria-hidden />
          </Button>
          <Button size="icon-sm" variant="ghost" onClick={() => player.seek(player.totalMs)} aria-label="Skip to the end">
            <FastForward aria-hidden />
          </Button>
        </div>
      </div>
      <div className="mt-2 h-1 overflow-hidden rounded-full bg-surface-3" aria-hidden>
        <div className="h-full rounded-full bg-accent transition-[width] duration-150" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Progress column (shared by live + replay)                           */
/* ------------------------------------------------------------------ */

function ProgressColumn({
  folded,
  elapsedMs,
  streamNote,
  model,
}: {
  folded: ReturnType<typeof foldEvents>;
  elapsedMs: number;
  streamNote?: React.ReactNode;
  /** The run's generation model: expected stage times come from past console runs with it. */
  model: string | null;
}) {
  const estimates = useStageEstimates(model, { enabled: !!model });
  return (
    <Panel
      title="Stage timeline"
      icon={ListChecks}
      description="Stages report as the pipeline runs. Failed or timed-out stages leave their results unknown."
      actions={<ElapsedClock ms={elapsedMs} />}
    >
      {streamNote}
      <StageTimeline folded={folded} elapsedMs={elapsedMs} estimates={estimates.data ?? null} />
      {folded.errors.length ? (
        <div role="alert" className="mt-3 rounded-md border border-dashed border-unknown/70 bg-unknown/5 px-3 py-2 text-sm text-unknown-fg">
          {folded.errors.map((e, i) => (
            <p key={i}>Run process error: {e}. The outcome is unknown.</p>
          ))}
        </div>
      ) : null}
    </Panel>
  );
}

function AttemptsPanel({ folded }: { folded: ReturnType<typeof foldEvents> | null }) {
  return (
    <Panel title="Agent attempts" icon={Radio} description="Each try of a check sequence, with the verifier's outcome.">
      {folded ? <AttemptList attempts={folded.attempts} /> : <p className="text-base text-fg-muted">Attempts appear here once a run starts.</p>}
    </Panel>
  );
}

function useClock(running: boolean, startWall: number | null) {
  const [now, setNow] = React.useState(Date.now());
  React.useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => setNow(Date.now()), 200);
    return () => window.clearInterval(id);
  }, [running]);
  return startWall === null ? 0 : Math.max(0, now - startWall);
}

function LiveRun({
  runId,
  stub,
  stream,
  folded,
  model,
  onReset,
}: {
  runId: string;
  stub: boolean;
  stream: EventStreamState;
  folded: ReturnType<typeof foldEvents>;
  model: string | null;
  onReset: () => void;
}) {
  const [startWall] = React.useState(() => Date.now());
  const running = stream.status === "connecting" || stream.status === "open" || stream.status === "reconnecting";
  const clock = useClock(running, startWall);
  const [frozen, setFrozen] = React.useState<number | null>(null);
  React.useEffect(() => {
    if (!running && frozen === null && stream.status !== "idle") setFrozen(Date.now() - startWall);
  }, [running]); // eslint-disable-line react-hooks/exhaustive-deps
  const cancel = useCancelAudit();
  const [confirmOpen, setConfirmOpen] = React.useState(false);
  const lastOffset = folded.done?.offset ?? null;
  const elapsed = frozen !== null ? (lastOffset ?? frozen) : clock;

  const note = folded.cancelled ? (
    <div role="status" className="mb-4 rounded-md border border-dashed border-unknown/70 bg-unknown/5 px-3 py-2 text-sm text-unknown-fg">
      {folded.cancelled.interrupted
        ? "Run interrupted: its process is gone (the console server restarted or the process was stopped). "
        : "Run cancelled from the console. "}
      {folded.cancelled.unfinished.length ? `Not finished: ${folded.cancelled.unfinished.join(", ")}. ` : ""}
      Their outcome is unknown.
    </div>
  ) : stream.status === "reconnecting" ? (
    <div role="status" className="mb-4 flex items-center gap-2 rounded-md border border-dashed border-unknown/70 bg-unknown/5 px-3 py-2 text-sm text-unknown-fg" data-testid="stream-reconnecting">
      <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden />
      Connection to the run lost: reconnecting… Stages shown are the last received; missed events are caught up on reconnect.
    </div>
  ) :
    stream.status === "error" ? (
      <div role="alert" className="mb-4 rounded-md border border-dashed border-unknown/70 bg-unknown/5 px-3 py-2 text-sm text-unknown-fg">
        {stream.error ?? "The event stream closed before the run reported completion."} The outcome is unknown.
      </div>
    ) : null;

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface px-5 py-3">
        <div className="flex min-w-0 items-center gap-3">
          <span className={cn("h-2.5 w-2.5 shrink-0 rounded-full", running ? "animate-pulse bg-accent" : stream.status === "done" && !folded.cancelled ? "bg-accent" : "bg-unknown")} aria-hidden />
          <span className="text-sm text-fg-muted">{stream.status === "reconnecting" ? "Reconnecting…" : running ? "Live run" : folded.cancelled ? (folded.cancelled.interrupted ? "Run interrupted" : "Run cancelled") : stream.status === "done" ? "Run finished" : "Stream ended"}</span>
          <span className="truncate font-mono text-sm text-fg" title={runId}>
            {runId}
          </span>
          {stub ? <StubMarker /> : null}
        </div>
        <div className="flex items-center gap-2">
          {running ? (
            <Button size="sm" variant="outline" onClick={() => setConfirmOpen(true)} disabled={cancel.isPending}>
              {cancel.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <Square aria-hidden />}
              {cancel.isPending ? "Stopping" : "Cancel run"}
            </Button>
          ) : null}
          <Button size="sm" variant="ghost" onClick={onReset} disabled={running}>
            <RotateCcw aria-hidden />
            New audit
          </Button>
        </div>
      </div>
      <Dialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>Cancel this run?</DialogTitle>
            <DialogDescription>
              Stops the pipeline process for <span className="font-mono">{runId}</span>. Stages that have not finished get no
              outcome: they are shown as unknown, not as failed or negative. Files already written stay on disk.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setConfirmOpen(false)}>
              Keep running
            </Button>
            <Button
              variant="secondary"
              onClick={() => {
                setConfirmOpen(false);
                cancel.mutate(runId);
              }}
            >
              <Square aria-hidden />
              Cancel run
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {cancel.isError ? (
        <p role="alert" className="text-sm text-unknown-fg">
          Could not cancel: {apiErrorBody(cancel.error)?.error ?? cancel.error.message}
        </p>
      ) : cancel.data && !cancel.data.cancelled ? (
        <p role="status" className="text-sm text-fg-muted">Not cancelled: {cancel.data.reason}</p>
      ) : null}
      <ProgressColumn folded={folded} elapsedMs={elapsed} streamNote={note} model={model} />
    </>
  );
}

/* ------------------------------------------------------------------ */
/* Page                                                                 */
/* ------------------------------------------------------------------ */

export default function AuditPage() {
  const [params, setParams] = useSearchParams();
  const replayParam = params.get("replay");
  const liveParam = params.get("run");
  const mode: Mode = replayParam || params.get("mode") === "replay" ? "replay" : "audit";
  const runs = useRuns();
  const defaultReplay = defaultReplayRun(runs.data);
  const replayId = mode === "replay" ? replayParam ?? defaultReplay?.run_id ?? null : null;
  const liveId = mode === "audit" ? liveParam : null;

  const setMode = (m: Mode) => {
    const next = new URLSearchParams();
    if (m === "replay") next.set("mode", "replay");
    else if (liveParam) next.set("run", liveParam);
    setParams(next, { replace: true });
  };

  // Replay
  const replay = useReplay(replayId ?? undefined);
  const player = useReplayPlayer(replay.data?.events, { autoPlay: true });
  const replayFolded = React.useMemo(() => foldEvents(player.visible), [player.visible]);
  const replaySummary = runs.data?.find((r) => r.run_id === replayId);
  const avail = useAvailableModels();

  // Live
  const liveStream = useEventStream(liveId);
  const liveFolded = React.useMemo(() => foldEvents(liveStream.events), [liveStream.events]);
  const liveFinished = liveStream.status === "done";
  const liveExit = liveStream.done?.exit_code ?? null;
  // Stub flag: from the start response, else from the run's console-request.json (runs list).
  const [started, setStarted] = React.useState<{ res: AuditStarted; req: AuditRequest } | null>(null);
  const liveSummary = runs.data?.find((r) => r.run_id === liveId);
  // The run's model: the one sent in the request, else the run's record, else the pipeline default for its provider.
  const liveModel =
    (started?.res.run_id === liveId ? started?.req.model || null : null) ??
    liveSummary?.model ??
    (() => {
      const provider = (started?.res.run_id === liveId ? started?.req.provider : null) ?? liveSummary?.provider ?? avail.data?.default_provider ?? null;
      return provider ? avail.data?.default_models?.[provider] ?? null : null;
    })();
  const liveStub =
    (started?.res.run_id === liveId ? started?.res.stub : undefined) ?? liveSummary?.stub ?? false;

  return (
    <>
      <PageHeader
        title="Audit"
        description={
          <>
            Run the pipeline on a contract: scan, rank, generate a <Term k="check_sequence">check sequence</Term>, verify
            with two fresh replays, record in the registry.
          </>
        }
        subtitle={mode === "replay" ? (replayId ? `Replay of ${replayId}` : "Replay") : liveId ?? "New audit"}
        actions={
          <Tabs value={mode} onValueChange={(v) => setMode(v as Mode)}>
            <TabsList>
              <TabsTrigger aria-controls={undefined} value="audit">
                <ScanSearch className="h-4 w-4" aria-hidden />
                New audit
              </TabsTrigger>
              <TabsTrigger aria-controls={undefined} value="replay">
                <PlayCircle className="h-4 w-4" aria-hidden />
                Replay a recorded run
              </TabsTrigger>
            </TabsList>
          </Tabs>
        }
      />

      <div className="flex flex-col gap-6">
        {mode === "replay" && replayId ? (
          <ReplayBanner runId={replayId} recordedAt={replaySummary?.written_at} stub={replaySummary?.stub === true} player={player} />
        ) : null}

        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
          {/* Left: input or replay picker */}
          <div className="flex min-w-0 flex-col gap-6">
            {mode === "audit" ? (
              <Panel title="Contract" icon={ScanSearch} description="Choose the source and the run options.">
                <AuditInput
                  busy={!!liveId && (liveStream.status === "open" || liveStream.status === "connecting" || liveStream.status === "reconnecting")}
                  onStarted={(r, req) => {
                    setStarted({ res: r, req });
                    setParams(new URLSearchParams({ run: r.run_id }), { replace: false });
                  }}
                  onReplay={(id) => setParams(new URLSearchParams(id ? { replay: id } : { mode: "replay" }), { replace: false })}
                />
              </Panel>
            ) : (
              <Panel
                title="Recorded run"
                icon={History}
                description="Plays the run's recorded events with their original timings."
                footer={<SourcesFootnote response={replay.data} />}
              >
                {runs.isPending ? (
                  <SkeletonBlock lines={3} />
                ) : runs.isError ? (
                  <ErrorState compact error={runs.error} onRetry={() => void runs.refetch()} />
                ) : !runs.data?.length ? (
                  <EmptyState compact title="No recorded runs" />
                ) : (
                  <div className="flex flex-col gap-4">
                    <RunPicker
                      runs={runs.data}
                      value={replayId ?? ""}
                      onChange={(id) => setParams(new URLSearchParams({ replay: id }), { replace: true })}
                    />
                    {replaySummary ? (
                      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
                        <div className="col-span-2 flex min-w-0 flex-col">
                          <dt className="text-xs text-fg-subtle">Contract</dt>
                          <dd className="min-w-0 text-fg">
                            {replaySummary.contract_path ? <WrapId value={replaySummary.contract_path} coarse /> : "not recorded"}
                          </dd>
                        </div>
                        <div className="flex flex-col">
                          <dt className="text-xs text-fg-subtle">Model</dt>
                          <dd className="truncate text-fg">{replaySummary.model ?? "not recorded"}</dd>
                        </div>
                        <div className="flex flex-col">
                          <dt className="text-xs text-fg-subtle">Recorded duration</dt>
                          <dd className="tabular text-fg">{formatMs(replaySummary.stage_ms_total)}</dd>
                        </div>
                        <div className="col-span-2 flex flex-col">
                          <dt className="text-xs text-fg-subtle">Timing source</dt>
                          <dd className="text-fg-muted">{replay.data?.timing_source ?? "not recorded"}</dd>
                        </div>
                      </dl>
                    ) : null}
                    {replay.isError ? <ErrorState compact title="Replay not available" error={replay.error} /> : null}
                    {replay.data && !replay.data.events.length ? (
                      <EmptyState compact title="This run has no recorded events" />
                    ) : null}
                  </div>
                )}
              </Panel>
            )}
            <AttemptsPanel folded={mode === "replay" ? replayFolded : liveId ? liveFolded : null} />
          </div>

          {/* Right: progress */}
          <div className="flex min-w-0 flex-col gap-6">
            {mode === "replay" ? (
              replay.isPending && replayId ? (
                <SkeletonBlock height={520} />
              ) : (
                <ProgressColumn folded={replayFolded} elapsedMs={player.elapsedMs} model={replaySummary?.model ?? null} />
              )
            ) : liveId ? (
              <LiveRun key={liveId} runId={liveId} stub={liveStub === true} stream={liveStream} folded={liveFolded} model={liveModel} onReset={() => setParams(new URLSearchParams(), { replace: false })} />
            ) : (
              <Panel title="Stage timeline" icon={ListChecks}>
                <EmptyState
                  icon={ScanSearch}
                  title="No run started"
                  description="Choose a contract and start an audit, or replay a recorded run to see the stages."
                  action={
                    <Button variant="outline" onClick={() => setMode("replay")}>
                      <PlayCircle aria-hidden />
                      Replay a recorded run
                    </Button>
                  }
                />
              </Panel>
            )}
          </div>
        </div>

        {/* Results */}
        {mode === "replay" && replayId && replayFolded.done ? (
          <RunResults key={`replay-${replayId}`} runId={replayId} exitCode={replayFolded.done.exit_code} />
        ) : null}
        {mode === "audit" && liveId && liveFinished ? (
          <RunResults key={`live-${liveId}`} runId={liveId} exitCode={liveExit} />
        ) : null}
      </div>
    </>
  );
}
