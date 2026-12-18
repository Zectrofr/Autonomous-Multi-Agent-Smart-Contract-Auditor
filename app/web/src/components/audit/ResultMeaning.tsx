/**
 * "What this result means" card under the run outcome: a plain reading of the headline verdict,
 * the recorded replay digests behind a CONFIRMED row, the fresh-contract (generated recipe) note,
 * and the next actions. Every value is read from the run's report rows and attempts.
 */
import type * as React from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Download, History, Loader2, ShieldCheck, Sparkles } from "lucide-react";
import { HashChip, NotAvailable, Term, VerdictBadge, WrapId } from "@/components";
import { Button } from "@/components/ui/button";
import type { Attempt, RunReport, RunRow } from "@/lib/api";
import { formatInt } from "@/lib/format";
import type { Headline } from "@/lib/run";
import { cn } from "@/lib/utils";

const enc = encodeURIComponent;

/**
 * A contract without a reviewed case recipe: pasted / uploaded (written under artifacts/<run>/input/)
 * or a source that matched no case target. Its check sequences come from generated recipes.
 */
export function isFreshContract(contract: RunReport["contract"] | null | undefined): boolean {
  if (!contract) return false;
  const path = typeof contract.path === "string" ? contract.path.replace(/\\/g, "/") : "";
  if (/(^|\/)input\/[^/]+\.sol$/i.test(path)) return true;
  const mt = contract.matching_targets;
  return Array.isArray(mt) && mt.length === 0;
}

function FreshContractNote({ rows }: { rows: RunRow[] }) {
  const generated = rows.filter((r) => r.recipe_kind === "generated");
  const others = rows.length - generated.length;
  return (
    <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-2/50 px-4 py-3" data-testid="fresh-contract-note">
      <p className="flex items-start gap-2 text-sm text-fg-muted">
        <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-fg-subtle" aria-hidden />
        <span>
          This contract has no reviewed case recipe, so its <Term k="check_sequence">check sequences</Term> come from generated
          recipes: property templates filled in from the scanned contract. Their outcomes are shown exactly as recorded.
        </span>
      </p>
      {generated.length ? (
        <ul className="flex flex-col gap-1.5 pl-6">
          {generated.map((r) => (
            <li key={r.finding_id} className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-sm">
              <span className="tabular shrink-0 font-mono text-fg-subtle">#{r.rank ?? "?"}</span>
              <span className="min-w-0 text-fg">{r.category ?? <NotAvailable />}</span>
              <VerdictBadge
                verdict={r.outcome?.verdict}
                execution_status={r.outcome?.execution_status}
                reason_code={r.outcome?.reason_code}
                testStatus={r.test_status}
                size="sm"
              />
              {r.review_status ? <span className="text-xs text-fg-subtle">recipe {r.review_status.toLowerCase()}</span> : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="pl-6 text-sm text-fg-subtle">No generated recipe was run for this contract.</p>
      )}
      {others > 0 ? (
        <p className="pl-6 text-xs text-fg-subtle">
          {formatInt(others)} other ranked finding{others === 1 ? "" : "s"} had no recipe: Not tested (unknown), not negative.
        </p>
      ) : null}
    </div>
  );
}

function DigestLine({ attempt }: { attempt: Attempt | undefined }) {
  const rp = attempt?.replays;
  const digests = rp?.observation_digests ?? null;
  return (
    <div className="flex flex-col gap-1.5 text-sm" data-testid="meaning-digests">
      <span className="text-fg-subtle">
        Recorded <Term k="replay_digest">replay digests</Term>
        {attempt?.attempt_id ? (
          <>
            {" "}for <WrapId value={attempt.attempt_id} coarse className="font-mono text-xs" />
          </>
        ) : null}
      </span>
      {digests && digests.length ? (
        <div className="flex flex-wrap items-center gap-2">
          {digests.map((d, i) => (
            <span key={i} className="inline-flex items-center gap-1.5">
              <span className="text-xs text-fg-subtle">replay {i + 1}</span>
              <HashChip value={d} />
            </span>
          ))}
          {rp?.digests_match === true ? (
            <span className="text-xs font-semibold text-accent">match</span>
          ) : rp?.digests_match === false ? (
            <span className="text-xs font-semibold text-unknown-fg">do not match</span>
          ) : (
            <NotAvailable label="match not recorded" />
          )}
        </div>
      ) : (
        <span className="text-fg-muted">not recorded</span>
      )}
    </div>
  );
}

export interface ResultMeaningProps {
  runId: string;
  headline: Headline;
  rows: RunRow[];
  attempts: Attempt[];
  contract: RunReport["contract"] | null;
  /** Number of registry records (null while unknown). */
  registryRecords: number | null;
  verifyPending: boolean;
  onVerifyRegistry: () => void;
}

export function ResultMeaning({
  runId,
  headline: h,
  rows,
  attempts,
  contract,
  registryRecords,
  verifyPending,
  onVerifyRegistry,
}: ResultMeaningProps) {
  const fresh = isFreshContract(contract);
  const confirmedRow = rows.find((r) => r.outcome?.verdict === "CONFIRMED");
  const confirmedAttempt = confirmedRow ? attempts.find((a) => a.attempt_id === confirmedRow.outcome?.attempt_id) : undefined;
  const untested = h.total - h.tested;

  let body: React.ReactNode;
  if (h.kind === "confirmed") {
    body = (
      <>
        <p className="measure text-base text-fg">
          <Term k="CONFIRMED">Confirmed</Term> means the violation was reproduced: the independent oracle flagged the property and two
          fresh replays produced matching observation digests. {formatInt(h.count)} of {formatInt(h.total)} ranked findings reached it.
        </p>
        <DigestLine attempt={confirmedAttempt} />
      </>
    );
  } else if (h.kind === "no-violation") {
    body = (
      <p className="measure text-base text-fg">
        <Term k="UNCONFIRMED">No violation established</Term> means nothing was established within the budget of this run. It is not a safety claim:
        the finding may still be real; this run did not reproduce it.
      </p>
    );
  } else if (h.total === 0) {
    body = (
      <p className="measure text-base text-fg" data-testid="no-findings-meaning">
        Nothing was tested in this run: no finding reached the ranking step. The contract is not shown as safe; its outcome is{" "}
        <Term k="no_verdict">Not tested (unknown)</Term>. See the stage timeline for why (scanner status and notes).
      </p>
    );
  } else {
    body = (
      <p className="measure text-base text-fg">
        No ranked finding reached a verdict (<Term k="no_verdict">Not tested (unknown)</Term>). The outcome is unknown: not negative and
        not safe.
      </p>
    );
  }

  return (
    <section
      aria-labelledby="meaning-title"
      className={cn(
        "flex flex-col gap-4 rounded-card border bg-surface px-6 py-5 shadow-card",
        h.kind === "unknown" ? "border-dashed border-unknown/60" : "border-border",
      )}
      data-testid="result-meaning"
    >
      <h2 id="meaning-title" className="text-lg font-semibold text-fg">
        What this result means
      </h2>
      {body}
      {h.kind !== "unknown" && untested > 0 ? (
        <p className="text-sm text-fg-muted">
          {formatInt(untested)} of {formatInt(h.total)} ranked findings got no verdict: their outcome is unknown, not negative.
        </p>
      ) : null}
      {fresh ? <FreshContractNote rows={rows} /> : null}
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Next actions">
        <span className="eyebrow mr-2">Next</span>
        <Button asChild size="sm" variant="outline">
          <Link to={`/runs/${enc(runId)}`}>
            <ArrowRight aria-hidden />
            Open run detail
          </Link>
        </Button>
        <Button asChild size="sm" variant="outline">
          <a href={`/api/runs/${enc(runId)}/evidence.zip`} download>
            <Download aria-hidden />
            Download evidence
          </a>
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={verifyPending || !registryRecords}
          onClick={onVerifyRegistry}
          title={registryRecords === 0 ? "This run has no registry record to verify." : undefined}
        >
          {verifyPending ? <Loader2 className="animate-spin" aria-hidden /> : <ShieldCheck aria-hidden />}
          Verify registry
        </Button>
        <Button asChild size="sm" variant="ghost">
          <Link to={`/audit?replay=${enc(runId)}`}>
            <History aria-hidden />
            Replay this run
          </Link>
        </Button>
        {registryRecords === 0 ? <span className="text-xs text-fg-subtle">No registry record to verify.</span> : null}
      </div>
    </section>
  );
}
