/**
 * Shared pieces of the check sequence display: placeholder chips ("target contract", raw placeholder in the
 * tooltip), ETH amounts (raw wei in the tooltip), the neutral summary line with the sender note, and the model's
 * proposal text kept verbatim under a disclosure.
 */
import { SimpleTooltip } from "@/components/ui/tooltip";
import { formatEth, placeholderLabel, sequenceSummary, stepSender } from "@/lib/checkSequence";
import { cn } from "@/lib/utils";
import { useManifest } from "@/lib/api";

/** A `$name` placeholder (resolved by the verifier at run time) in words; the raw placeholder is in the tooltip. */
export function Placeholder({ v, className }: { v: string; className?: string }) {
  const label = placeholderLabel(v) ?? v;
  const isActor = v === "$actor";
  return (
    <SimpleTooltip content={<span>Recorded as <code className="font-mono">{v}</code>, resolved by the verifier at run time</span>}>
      <span
        tabIndex={0}
        aria-label={`${label} (recorded as ${v})`}
        className={cn(
          "inline-flex items-center rounded-sm border px-1.5 text-xs leading-5",
          isActor ? "border-accent/50 bg-accent/10 text-accent" : "border-border-strong bg-surface-2 text-fg-muted",
          className,
        )}
      >
        {label}
      </span>
    </SimpleTooltip>
  );
}

/** Wei as ETH; the raw wei is in the tooltip. Values that are not whole wei are shown as recorded. */
export function EthAmount({ wei, className }: { wei: unknown; className?: string }) {
  const eth = formatEth(wei);
  const raw = typeof wei === "string" || typeof wei === "number" ? String(wei) : null;
  if (!eth) return raw ? <span className={cn("font-mono", className)}>{raw} (as recorded)</span> : <span className="italic text-fg-subtle">not recorded</span>;
  return (
    <SimpleTooltip content={<span className="font-mono">{raw} wei</span>}>
      <span tabIndex={0} aria-label={`${eth} (${raw} wei)`} className={cn("tabular", className)}>
        {eth}
      </span>
    </SimpleTooltip>
  );
}

/**
 * The first line of a check sequence: a summary built from the steps, then one sender note for the whole
 * sequence. `actorId` is the recorded actor (manifest actor_privileges.privilege); null when not read.
 */
export function SequenceSummary({
  steps,
  actorId,
  actorKnown = true,
  className,
}: {
  steps: unknown[];
  actorId: string | null;
  /** false while the manifest is still being read */
  actorKnown?: boolean;
  className?: string;
}) {
  const recordedSenders = steps.map(stepSender);
  const anyRecorded = recordedSenders.some(Boolean);
  return (
    <div className={cn("flex min-w-0 flex-col gap-1", className)}>
      <p className="text-base font-medium text-fg" data-testid="sequence-summary">
        {sequenceSummary(steps)}
      </p>
      {steps.length && !anyRecorded ? (
        <p className="text-sm text-fg-subtle" data-testid="sequence-sender">
          Sender: default actor ({actorKnown ? (actorId ?? "actor id not recorded") : "reading the manifest"}) for every step. The verifier
          sends each step from the recipe's actor account; a proposal cannot name a sender.
        </p>
      ) : null}
    </div>
  );
}

/** The model's proposal text, verbatim, collapsed. */
export function ProposalText({ text, author }: { text: string | null | undefined; author?: string | null }) {
  if (!text) return null;
  return (
    <details className="text-sm">
      <summary className="cursor-pointer text-fg-subtle hover:text-fg">Model's proposal text (as recorded)</summary>
      <blockquote className="measure mt-2 border-l-2 border-border-strong pl-3 text-fg-muted">
        {text}
        {author ? <footer className="mt-1 font-mono text-xs text-fg-subtle">{author}</footer> : null}
      </blockquote>
    </details>
  );
}

/** SequenceSummary that reads the actor id from the attempt's manifest (actor_privileges.privilege). */
export function AttemptSequenceSummary({
  runId,
  attemptId,
  hasManifest,
  steps,
}: {
  runId: string;
  attemptId: string | null | undefined;
  hasManifest?: boolean | null;
  steps: unknown[];
}) {
  const m = useManifest(runId, hasManifest === false ? null : attemptId);
  const d = m.data as Record<string, unknown> | undefined;
  const priv = d && typeof d.actor_privileges === "object" && d.actor_privileges ? (d.actor_privileges as Record<string, unknown>) : null;
  return (
    <SequenceSummary
      steps={steps}
      actorId={priv && typeof priv.privilege === "string" ? priv.privilege : null}
      actorKnown={!(m.isPending && hasManifest !== false && !!attemptId)}
    />
  );
}
