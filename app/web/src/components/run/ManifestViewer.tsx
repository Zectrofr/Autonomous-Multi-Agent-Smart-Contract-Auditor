import { BadgeCheck, Loader2, ShieldCheck, TriangleAlert } from "lucide-react";
import { ErrorState, SkeletonBlock, SourcesFootnote } from "@/components";
import { Button } from "@/components/ui/button";
import { useManifest, useValidateManifest, type ValidateManifestResult } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ManifestTree } from "./ManifestTree";
import { PrintHash } from "./PrintHash";

type Obj = Record<string, unknown>;

function stripSourced(d: unknown): unknown {
  if (!d || typeof d !== "object" || Array.isArray(d)) return d;
  const { sources: _s, missing: _m, ...rest } = d as Obj;
  void _s;
  void _m;
  return rest;
}

/** Inline result of POST /validate-manifest. ok true = valid; false = problems; null / failed request = unknown. */
export function ValidationResult({ result, error }: { result?: ValidateManifestResult; error?: Error | null }) {
  if (error)
    return (
      <div role="alert" className="rounded-md border border-dashed border-unknown/60 bg-unknown/5 px-3 py-2 text-sm text-unknown-fg">
        Validation request failed; the manifest state is unknown. {error.message}
      </div>
    );
  if (!result) return null;
  const ok = result.ok;
  const problems = Array.isArray(result.problems) ? result.problems : [];
  return (
    <div
      role="status"
      className={cn(
        "flex min-w-0 flex-col gap-2 rounded-md border px-3 py-2 text-sm",
        ok === true ? "border-accent/40 bg-accent/5" : "border-dashed border-unknown/60 bg-unknown/5",
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        {ok === true ? <BadgeCheck className="h-4 w-4 text-accent" aria-hidden /> : <TriangleAlert className="h-4 w-4 text-unknown-fg" aria-hidden />}
        <span className={ok === true ? "font-semibold text-accent" : "font-semibold text-unknown-fg"}>
          {ok === true ? "Manifest valid" : ok === false ? "Manifest validation reported problems" : "No validation result (unknown)"}
        </span>
        {typeof result.status === "string" ? <span className="text-xs text-fg-subtle">status {result.status}</span> : null}
        {typeof result.exit_code === "number" ? <span className="text-xs text-fg-subtle">exit code {result.exit_code}</span> : null}
        {typeof result.started_at === "string" ? <span className="text-xs text-fg-subtle">checked {formatDate(result.started_at)}</span> : null}
      </div>
      {typeof result.command === "string" ? <code className="break-all text-xs text-fg-subtle">{result.command}</code> : null}
      {problems.length ? (
        <ul className="list-disc pl-5 text-fg-muted">
          {problems.map((p, i) => (
            <li key={i}>{typeof p === "string" ? p : JSON.stringify(p)}</li>
          ))}
        </ul>
      ) : null}
      {result.output ? (
        <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-all rounded-sm bg-surface-2 px-2 py-1.5 font-mono text-xs text-fg-muted">
          {result.output}
        </pre>
      ) : null}
    </div>
  );
}

/** "Validate manifest" button with its result inline (runs the read-only independent check). */
export function ValidateManifest({ runId, attemptId, disabled }: { runId: string; attemptId: string | null; disabled?: boolean }) {
  const m = useValidateManifest(runId);
  // a result belongs to the attempt it was run for
  const forThis = m.variables === attemptId;
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2 print:hidden">
        <Button
          variant="secondary"
          size="sm"
          onClick={() => attemptId && m.mutate(attemptId)}
          disabled={!attemptId || m.isPending || disabled}
        >
          {m.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <ShieldCheck aria-hidden />}
          {m.isPending ? "Validating" : "Validate manifest"}
        </Button>
        {!forThis || (!m.data && !m.error) ? (
          <span className="text-xs text-fg-subtle">Re-runs the independent manifest check (read-only).</span>
        ) : null}
      </div>
      {forThis ? <ValidationResult result={m.data} error={m.error} /> : null}
    </div>
  );
}

/** Evidence manifest of one attempt: recorded hash, Validate manifest inline, collapsible tree. */
export function ManifestViewer({
  runId,
  attemptId,
  manifestSha256,
  hasManifest,
  maxHeight = 520,
}: {
  runId: string;
  attemptId: string | null;
  manifestSha256?: string | null;
  hasManifest?: boolean;
  maxHeight?: number | string;
}) {
  const q = useManifest(runId, hasManifest === false ? null : attemptId);
  if (!attemptId)
    return <p className="text-base text-fg-muted">No attempt selected; findings without an attempt have no manifest.</p>;
  if (hasManifest === false)
    return (
      <p className="rounded-md border border-dashed border-unknown/60 bg-unknown/5 px-3 py-2 text-sm text-unknown-fg">
        No evidence manifest was recorded for attempt <span className="break-all font-mono">{attemptId}</span>: not recorded.
      </p>
    );
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="grid min-w-0 grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-1">
          <span className="eyebrow">Attempt</span>
          <span className="break-all font-mono text-sm text-fg">{attemptId}</span>
          <span className="eyebrow mt-2">Manifest sha256 (recorded)</span>
          <PrintHash value={manifestSha256} missingLabel="not recorded" head={14} tail={10} />
        </div>
        <ValidateManifest runId={runId} attemptId={attemptId} />
      </div>
      {q.isPending ? (
        <SkeletonBlock height={240} />
      ) : q.isError ? (
        <ErrorState compact title="Could not load the manifest" error={q.error} onRetry={() => void q.refetch()} />
      ) : (
        <>
          <ManifestTree data={stripSourced(q.data)} maxHeight={maxHeight} />
          <SourcesFootnote response={q.data} />
        </>
      )}
    </div>
  );
}
