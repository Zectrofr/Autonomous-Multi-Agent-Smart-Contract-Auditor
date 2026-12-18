import * as React from "react";
import { CircleDashed, FileCode2, ListOrdered, ScrollText, Split, X } from "lucide-react";
import {
  CodeViewer,
  EmptyState,
  ErrorState,
  NotAvailable,
  Panel,
  SkeletonBlock,
  SourcesFootnote,
  Term,
  VerdictBadge,
  WrapId,
} from "@/components";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useManifest, useRunAttempts, useRunSource, type Attempt, type RunRow } from "@/lib/api";
import { formatInt, formatMs, formatScore } from "@/lib/format";
import { VERDICT_LABELS } from "@/lib/verdicts";
import { cn } from "@/lib/utils";
import { ManifestViewer } from "./ManifestViewer";
import { PrintHash } from "./PrintHash";
import { ReplayDigests } from "./ReplayDigests";
import { StepTimeline } from "./StepTimeline";
import { EthAmount, Placeholder, ProposalText, SequenceSummary } from "./SequenceParts";

export const FINDING_TABS = ["sequence", "source", "replays", "manifest"] as const;
export type FindingTab = (typeof FINDING_TABS)[number];
export const isFindingTab = (v: string | null): v is FindingTab => !!v && (FINDING_TABS as readonly string[]).includes(v);

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

function Field({ label, children, className }: { label: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex min-w-0 flex-col gap-1", className)}>
      <dt className="eyebrow">{label}</dt>
      <dd className="min-w-0 text-sm text-fg">{children}</dd>
    </div>
  );
}

/** Attempts recorded for a finding's job (joined by job_id from the report row), oldest try first. */
export function attemptsForRow(row: RunRow | undefined, attempts: Attempt[]): Attempt[] {
  const job = typeof row?.job_id === "string" ? row.job_id : null;
  if (!job) return [];
  return attempts.filter((a) => a.job_id === job).sort((a, b) => (a.try ?? 0) - (b.try ?? 0));
}

export function FindingDetail({
  runId,
  findingId,
  row,
  tab,
  onTab,
  attemptId,
  onAttempt,
  onClose,
}: {
  runId: string;
  findingId: string;
  row: RunRow | undefined;
  tab: FindingTab | null;
  onTab: (t: FindingTab) => void;
  attemptId: string | null;
  onAttempt: (id: string) => void;
  onClose: () => void;
}) {
  const attemptsQ = useRunAttempts(runId);
  const own = React.useMemo(() => attemptsForRow(row, attemptsQ.data?.attempts ?? []), [row, attemptsQ.data]);
  const selected =
    own.find((a) => a.attempt_id === attemptId) ??
    own.find((a) => a.attempt_id && a.attempt_id === row?.outcome?.attempt_id) ??
    own[own.length - 1];
  const hasAttempt = !!selected;
  const activeTab: FindingTab = tab ?? (hasAttempt ? "sequence" : "source");

  const actions = (
    <Button variant="ghost" size="sm" onClick={onClose} className="print:hidden">
      <X aria-hidden /> Close
    </Button>
  );

  if (!row)
    return (
      <Panel id="finding-detail" title="Finding detail" icon={Split} actions={actions}>
        <EmptyState
          compact
          title="Finding not in this run"
          description={`No row of this run's report.json has finding id ${findingId}. The link may point to another run.`}
        />
      </Panel>
    );

  return (
    <Panel
      id="finding-detail"
      title={
        <span>
          <Term k="finding">Finding</Term> detail
        </span>
      }
      icon={Split}
      actions={actions}
      description={<span className="break-all font-mono text-xs">{findingId}</span>}
      className="break-before-page"
    >
      <div className="flex min-w-0 flex-col gap-5">
        <dl className="grid min-w-0 grid-cols-2 gap-x-6 gap-y-4 xl:grid-cols-4">
          <Field label="Outcome">
            <span className="flex flex-col items-start gap-1">
              <VerdictBadge
                verdict={row.outcome?.verdict}
                execution_status={row.outcome?.execution_status}
                reason_code={row.outcome?.reason_code}
                testStatus={row.test_status}
              />
              <span className="font-mono text-xs text-fg-muted">
                {row.outcome?.execution_status ?? "execution status not recorded"} / {row.outcome?.reason_code ?? "reason code not recorded"}
              </span>
            </span>
          </Field>
          <Field label="Category / scanner">
            {row.category ?? "no category"} · {row.scanner ?? "no scanner"}
            {row.check && row.check !== row.category ? ` · ${row.check}` : ""}
          </Field>
          <Field label="Rank and ranking score">
            <span className="tabular">
              #{row.rank ?? "?"} · {formatScore(row.score)}
            </span>
            <span className="block text-xs text-fg-subtle">a ranking prediction, not a verdict</span>
          </Field>
          <Field label="Test status">{row.test_status ?? <NotAvailable />}</Field>
        </dl>

        {!hasAttempt ? (
          attemptsQ.isPending ? (
            <SkeletonBlock lines={3} />
          ) : attemptsQ.isError ? (
            <ErrorState compact title="Could not load attempts" error={attemptsQ.error} onRetry={() => void attemptsQ.refetch()} />
          ) : (
            <div role="note" className="flex gap-3 rounded-md border border-dashed border-unknown/60 bg-unknown/5 px-4 py-3 text-sm">
              <CircleDashed className="mt-0.5 h-4 w-4 shrink-0 text-unknown-fg" aria-hidden />
              <div className="flex flex-col gap-1">
                <span className="font-semibold text-unknown-fg">{VERDICT_LABELS.none}</span>
                <span className="text-fg-muted">
                  No attempt was recorded for this finding, so it has no verdict. This is not a negative result and says nothing about
                  whether the code is safe.
                </span>
                {typeof row.note === "string" ? <span className="text-fg-muted">Recorded note: {row.note}</span> : null}
              </div>
            </div>
          )
        ) : (
          <AttemptSummary attempts={own} selected={selected} onAttempt={onAttempt} />
        )}

        <Tabs value={activeTab} onValueChange={(v) => isFindingTab(v) && onTab(v)}>
          <TabsList className="print:hidden" aria-label="Finding detail sections">
            <TabsTrigger value="sequence">
              <ListOrdered className="h-4 w-4" aria-hidden /> Check sequence
            </TabsTrigger>
            <TabsTrigger value="source">
              <FileCode2 className="h-4 w-4" aria-hidden /> Source lines
            </TabsTrigger>
            <TabsTrigger value="replays">
              <Split className="h-4 w-4" aria-hidden /> Replays
            </TabsTrigger>
            <TabsTrigger value="manifest">
              <ScrollText className="h-4 w-4" aria-hidden /> Evidence manifest
            </TabsTrigger>
          </TabsList>
          {/* forceMount keeps every section in the DOM; print.css shows the inactive ones on paper */}
          <TabsContent value="sequence" forceMount className="finding-tab data-[state=inactive]:hidden">
            <PrintHeading>Check sequence</PrintHeading>
            {selected ? (
              <SequenceTab runId={runId} a={selected} />
            ) : (
              <p className="text-sm text-fg-muted">
                No check sequence: <NotAvailable label="not recorded" /> (no attempt for this finding).
              </p>
            )}
          </TabsContent>
          <TabsContent value="source" forceMount className="finding-tab data-[state=inactive]:hidden">
            <PrintHeading>Source lines</PrintHeading>
            <SourceTab runId={runId} findingId={findingId} active={activeTab === "source"} />
          </TabsContent>
          <TabsContent value="replays" forceMount className="finding-tab data-[state=inactive]:hidden">
            <PrintHeading>Replays</PrintHeading>
            {selected ? (
              <ReplayDigests replays={selected.replays} />
            ) : (
              <p className="text-sm text-fg-muted">
                No replays: <NotAvailable label="not recorded" /> (no attempt for this finding).
              </p>
            )}
          </TabsContent>
          <TabsContent value="manifest" forceMount className="finding-tab data-[state=inactive]:hidden">
            <PrintHeading>Evidence manifest</PrintHeading>
            {selected ? (
              activeTab === "manifest" ? (
                <ManifestViewer
                  runId={runId}
                  attemptId={selected.attempt_id}
                  manifestSha256={selected.manifest_sha256}
                  hasManifest={selected.has_manifest}
                  maxHeight={440}
                />
              ) : (
                <p className="text-sm text-fg-muted">
                  The full manifest of this attempt is printed in the Evidence manifest section.
                </p>
              )
            ) : (
              <p className="text-sm text-fg-muted">
                No evidence manifest: <NotAvailable label="not recorded" /> (no attempt for this finding).
              </p>
            )}
          </TabsContent>
        </Tabs>
        <SourcesFootnote response={attemptsQ.data} />
      </div>
    </Panel>
  );
}

function PrintHeading({ children }: { children: React.ReactNode }) {
  return <h3 className="mb-2 mt-4 hidden text-lg font-semibold text-fg print:block">{children}</h3>;
}

function AttemptSummary({ attempts, selected, onAttempt }: { attempts: Attempt[]; selected: Attempt; onAttempt: (id: string) => void }) {
  return (
    <div className="flex min-w-0 flex-col gap-3 rounded-md border border-border bg-surface-2/30 p-4">
      {attempts.length > 1 ? (
        <div className="flex flex-wrap items-center gap-2 print:hidden" role="group" aria-label="Tries">
          <span className="eyebrow">Try</span>
          {attempts.map((a) => (
            <Button
              key={a.attempt_id ?? `${a.job_id}-${a.try}`}
              size="sm"
              variant={a === selected ? "secondary" : "outline"}
              aria-pressed={a === selected}
              onClick={() => a.attempt_id && onAttempt(a.attempt_id)}
              disabled={!a.attempt_id}
            >
              {a.try ?? "?"}
              <VerdictBadge verdict={a.verdict} execution_status={a.execution_status} reason_code={a.reason_code} size="sm" noTooltip />
            </Button>
          ))}
        </div>
      ) : null}
      <dl className="grid min-w-0 grid-cols-1 gap-x-6 gap-y-3 xl:grid-cols-2">
        <Field label="Attempt">
          <span className="flex flex-wrap items-center gap-2">
            <VerdictBadge verdict={selected.verdict} execution_status={selected.execution_status} reason_code={selected.reason_code} size="sm" />
            <span className="break-all font-mono text-[length:calc(13px+var(--fs-bump))]">{selected.attempt_id ?? "attempt id not recorded"}</span>
          </span>
          <span className="block text-xs text-fg-subtle">
            try {selected.try ?? "?"} of {formatInt(attempts.length)} · {selected.execution_status ?? "status not recorded"} /{" "}
            <span className="font-mono">{selected.reason_code ?? "reason code not recorded"}</span> · verifier{" "}
            {formatMs(selected.verifier_ms ?? selected.ms)}
          </span>
        </Field>
        <Field label="Property checked">
          {selected.property_id ? <span className="font-mono">{selected.property_id}</span> : <NotAvailable label="not recorded" />}
        </Field>
        <Field label="Oracle id">
          {selected.oracle_id ? (
            <span className="text-[length:calc(13px+var(--fs-bump))]">
              <WrapId value={selected.oracle_id} coarse />
            </span>
          ) : (
            <NotAvailable label="not recorded" />
          )}
        </Field>
        <Field label="Manifest sha256">
          <PrintHash value={selected.manifest_sha256} missingLabel="not recorded" head={14} tail={10} />
        </Field>
      </dl>
    </div>
  );
}

function SequenceTab({ runId, a }: { runId: string; a: Attempt }) {
  // the manifest records the actor's privileges; read it only when there is one
  const m = useManifest(runId, a.has_manifest === false ? null : a.attempt_id);
  const priv = isObj(m.data) && isObj(m.data.actor_privileges) ? (m.data.actor_privileges as Obj) : null;
  const steps = Array.isArray(a.proposal_steps) ? a.proposal_steps : [];
  const actorNote = (
    <span>
      <span className="eyebrow mr-2">Actor</span>
      {m.isPending && a.has_manifest !== false ? (
        <span className="text-fg-subtle">reading the manifest</span>
      ) : priv ? (
        <span>
          <span className="font-mono">{typeof priv.privilege === "string" ? priv.privilege : "privilege not recorded"}</span>
          {typeof priv.funding_wei === "string" || typeof priv.funding_wei === "number" ? (
            <span className="text-fg-subtle">
              {" "}
              · funded <EthAmount wei={priv.funding_wei} className="text-fg-muted" />
            </span>
          ) : null}
          {typeof priv.max_steps === "number" ? <span className="text-fg-subtle"> · at most {priv.max_steps} steps</span> : null}
          <span className="text-fg-subtle"> (manifest actor_privileges). Steps that pass </span>
          <Placeholder v="$actor" />
          <span className="text-fg-subtle"> use the actor's address.</span>
        </span>
      ) : (
        <NotAvailable label="actor not recorded" />
      )}
    </span>
  );
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <SequenceSummary
        steps={steps}
        actorId={priv && typeof priv.privilege === "string" ? priv.privilege : null}
        actorKnown={!(m.isPending && a.has_manifest !== false)}
      />
      <ProposalText text={a.proposal_description} author={a.proposal_author} />
      <StepTimeline steps={steps} actorNote={actorNote} />
      {a.feedback ? (
        <details className="text-sm">
          <summary className="cursor-pointer text-fg-subtle hover:text-fg">Verifier feedback</summary>
          <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words rounded-sm bg-surface-2 px-3 py-2 font-mono text-xs text-fg-muted">
            {a.feedback}
          </pre>
        </details>
      ) : null}
    </div>
  );
}

function SourceTab({ runId, findingId, active }: { runId: string; findingId: string; active: boolean }) {
  const q = useRunSource(runId);
  if (q.isPending) return <SkeletonBlock height={240} />;
  if (q.isError) return <ErrorState compact title="Could not load the source" error={q.error} onRetry={() => void q.refetch()} />;
  const src = q.data;
  const f = src?.findings?.find((x) => x.finding_id === findingId);
  const lines = f?.lines ?? null;
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-fg-muted">
        <span>
          Lines:{" "}
          {lines ? (
            <span className="font-mono text-fg">
              {lines[0] === lines[1] ? lines[0] : `${lines[0]} to ${lines[1]}`}
            </span>
          ) : (
            <NotAvailable label={f ? "not recorded by the scanner" : "finding not in the scanner output"} />
          )}
        </span>
        {f?.contract || f?.function ? (
          <span>
            Location: <span className="font-mono text-fg">{[f.contract, f.function].filter(Boolean).join(" . ")}</span>
          </span>
        ) : null}
        {src?.solc ? (
          <span>
            solc <span className="font-mono text-fg">{src.solc}</span>
          </span>
        ) : null}
        <span className="inline-flex items-center gap-1">
          source <PrintHash value={src?.sha256 ?? null} missingLabel="not recorded" />
        </span>
      </div>
      {src?.text ? (
        <CodeViewer
          code={src.text}
          filename={src.path ?? undefined}
          highlights={lines ? [{ start: lines[0], end: lines[1], label: f?.category ?? undefined, active: true }] : []}
          scrollToHighlight={active}
          maxHeight={440}
        />
      ) : (
        <NotAvailable label="source text not available" />
      )}
      <SourcesFootnote response={src} />
    </div>
  );
}
