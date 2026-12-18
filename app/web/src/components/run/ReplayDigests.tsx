import { Equal, EqualNot, CircleDashed } from "lucide-react";
import { CopyButton, NotAvailable, Term } from "@/components";
import type { Attempt } from "@/lib/api";
import { cn } from "@/lib/utils";

/** A recorded per-replay flag; `warnOnNo` marks a false value as incomplete evidence (amber). */
function flag(v: boolean | null | undefined, yes: string, no: string, warnOnNo = true) {
  if (v === true) return <span className="text-fg">{yes}</span>;
  if (v === false) return <span className={warnOnNo ? "font-semibold text-unknown-fg" : "text-fg-muted"}>{no}</span>;
  return <span className="italic text-fg-subtle">not recorded</span>;
}

/** Both fresh-replay observation digests side by side with the recorded match flag (replay_comparison.json). */
export function ReplayDigests({ replays }: { replays: Attempt["replays"] }) {
  if (!replays)
    return (
      <p className="text-sm text-fg-muted">
        Replay comparison: <NotAvailable label="not recorded" /> (no replay_comparison.json for this attempt).
      </p>
    );
  const digests = Array.isArray(replays.observation_digests) ? replays.observation_digests : [];
  const n = Math.max(2, digests.length);
  const match = replays.digests_match;
  const cards = Array.from({ length: n }, (_, i) => i);
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div
        role="status"
        className={cn(
          "inline-flex w-fit items-center gap-2 rounded-md border px-3 py-1.5 text-sm font-semibold",
          match === true && "border-accent/50 bg-accent/10 text-accent",
          match === false && "border-dashed border-unknown/70 bg-unknown/5 text-unknown-fg",
          (match === null || match === undefined) && "border-dashed border-unknown/50 text-unknown-fg",
        )}
      >
        {match === true ? <Equal className="h-4 w-4" aria-hidden /> : match === false ? <EqualNot className="h-4 w-4" aria-hidden /> : <CircleDashed className="h-4 w-4" aria-hidden />}
        {match === true
          ? "Replay digests match (recorded)"
          : match === false
            ? "Replay digests differ (recorded)"
            : "Digest match not recorded"}
      </div>
      <div className="grid min-w-0 grid-cols-1 gap-3 xl:grid-cols-2">
        {cards.map((i) => {
          const d = digests[i];
          return (
            <div key={i} className="flex min-w-0 flex-col gap-2 rounded-md border border-border bg-surface-2/40 p-3 break-inside-avoid">
              <div className="flex items-center justify-between gap-2">
                <span className="eyebrow">
                  Replay {i + 1} {i === 0 ? <Term k="replay_digest">observation digest</Term> : "observation digest"}
                </span>
                {d ? <CopyButton value={d} label={`Copy replay ${i + 1} digest`} className="print:hidden" /> : null}
              </div>
              {d ? (
                <code className="break-all font-mono text-[length:calc(13px+var(--fs-bump))] leading-5 text-fg">{d}</code>
              ) : (
                <NotAvailable label="not recorded" />
              )}
              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs">
                <dt className="text-fg-subtle">violation observed</dt>
                <dd>{flag(replays.violated?.[i], "yes", "no", false)}</dd>
                <dt className="text-fg-subtle">evidence complete</dt>
                <dd>{flag(replays.evidence_complete?.[i], "yes", "no")}</dd>
                <dt className="text-fg-subtle">attribution ok</dt>
                <dd>{flag(replays.attribution_ok?.[i], "yes", "no")}</dd>
              </dl>
            </div>
          );
        })}
      </div>
    </div>
  );
}
