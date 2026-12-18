/**
 * Dataset scan funnel: corpus steps (scaled to the first step), scan-set steps (scaled to the scan set, so
 * the losses stay visible) and the finding count on its own bar (findings are not sources).
 * Statuses that are not results (compile blocked / failed, scan failed / timed out, without result) are
 * drawn as amber dashed segments: their outcome is unknown, never negative.
 * Every value comes from /api/dataset; a null value shows "not available".
 */
import * as React from "react";
import { NotAvailable } from "@/components";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { formatInt, formatPct, isAvailable } from "@/lib/format";
import { cn } from "@/lib/utils";

export interface UnknownPart {
  label: string;
  value: number | null;
  description?: string;
}

export interface ScanFunnelStep {
  key: string;
  label: string;
  value: number | null;
  description?: string;
  /** Statuses between the previous step and this one that carry no result (amber, unknown). */
  unknown?: UnknownPart[];
}

export interface ScanFunnelProps {
  corpus: ScanFunnelStep[];
  scan: ScanFunnelStep[];
  findings: { value: number | null; sourcesWithFindings: number | null; description?: string };
  missing?: string[];
}

function Label({ text, description }: { text: string; description?: string }) {
  const el = (
    <span
      className={cn(
        "truncate text-sm font-medium text-fg-muted",
        description && "underline decoration-dotted decoration-fg-subtle/60 underline-offset-4",
      )}
    >
      {text}
    </span>
  );
  return description ? (
    <SimpleTooltip content={<span className="block max-w-sm">{description}</span>}>
      <span tabIndex={0} className="min-w-0 rounded-sm">
        {el}
      </span>
    </SimpleTooltip>
  ) : (
    el
  );
}

function Row({
  step,
  scale,
  prev,
  missing,
  shareOf,
}: {
  step: ScanFunnelStep;
  scale: number | null;
  prev: number | null;
  missing?: string[];
  shareOf: string;
}) {
  const ok = isAvailable(step.value);
  const width = ok && scale && scale > 0 ? Math.max(0.6, (step.value! / scale) * 100) : 0;
  const parts = (step.unknown ?? []).filter((u) => isAvailable(u.value) && u.value! > 0);
  const unknownMissing = (step.unknown ?? []).filter((u) => !isAvailable(u.value));
  return (
    <li className="flex flex-col gap-1.5">
      <div className="grid grid-cols-[minmax(130px,190px)_minmax(0,1fr)_260px] items-center gap-4">
        <Label text={step.label} description={step.description} />
        <div className="relative flex h-7 min-w-0 overflow-hidden rounded-sm bg-surface-2">
          {ok ? <div className="h-full shrink-0 bg-accent" style={{ width: `${width}%` }} /> : null}
          {ok && scale
            ? parts.map((u) => (
                <div
                  key={u.label}
                  title={`${u.label}: ${formatInt(u.value)} (unknown)`}
                  className="h-full shrink-0 border border-dashed border-unknown/90 bg-unknown/25"
                  style={{ width: `max(4px, ${(u.value! / scale) * 100}%)` }}
                />
              ))
            : null}
        </div>
        <div className="flex items-baseline justify-end gap-2 text-right">
          {ok ? (
            <>
              <span className="tabular text-lg font-semibold text-fg">{formatInt(step.value)}</span>
              <span className="tabular w-36 text-sm text-fg-subtle">
                {isAvailable(prev) && prev! > 0 ? `${formatPct(step.value! / prev!)} of ${shareOf}` : ""}
              </span>
            </>
          ) : (
            <NotAvailable missing={missing} />
          )}
        </div>
      </div>
      {parts.length || unknownMissing.length ? (
        <div className="grid grid-cols-[minmax(130px,190px)_minmax(0,1fr)] gap-4">
          <span aria-hidden />
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm" aria-label={`Unknown outcomes before ${step.label}`}>
            {parts.map((u) => (
              <li key={u.label} className="flex items-center gap-1.5 text-unknown-fg">
                <span aria-hidden className="h-2.5 w-3.5 rounded-[2px] border border-dashed border-unknown/90 bg-unknown/25" />
                {u.description ? (
                  <SimpleTooltip content={<span className="block max-w-sm">{u.description}</span>}>
                    <span tabIndex={0} className="underline decoration-dotted decoration-unknown/60 underline-offset-4">
                      {u.label}
                    </span>
                  </SimpleTooltip>
                ) : (
                  <span>{u.label}</span>
                )}
                <span className="tabular font-semibold">{formatInt(u.value)}</span>
                <span className="text-fg-subtle">unknown</span>
              </li>
            ))}
            {unknownMissing.map((u) => (
              <li key={u.label} className="flex items-center gap-1.5 text-fg-muted">
                {u.label}: <NotAvailable />
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </li>
  );
}

function Group({
  title,
  note,
  steps,
  missing,
}: {
  title: string;
  note: React.ReactNode;
  steps: ScanFunnelStep[];
  missing?: string[];
}) {
  const scale = steps.find((s) => isAvailable(s.value) && s.value! > 0)?.value ?? null;
  return (
    <section className="flex flex-col gap-3" aria-label={title}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="eyebrow">{title}</h3>
        <span className="text-xs text-fg-subtle">{note}</span>
      </div>
      <ol className="flex flex-col gap-3">
        {steps.map((s, i) => (
          <Row key={s.key} step={s} scale={scale} prev={i === 0 ? null : (steps[i - 1]?.value ?? null)} missing={missing} shareOf="previous" />
        ))}
      </ol>
    </section>
  );
}

export function ScanFunnel({ corpus, scan, findings, missing }: ScanFunnelProps) {
  const perSource =
    isAvailable(findings.value) && isAvailable(findings.sourcesWithFindings) && findings.sourcesWithFindings! > 0
      ? findings.value! / findings.sourcesWithFindings!
      : null;
  return (
    <div className="flex flex-col gap-6" role="figure" aria-label="Scan funnel from the corpus inventory to scanner findings">
      <Group title="Corpus" note="bars scaled to the first step" steps={corpus} missing={missing} />
      <Group
        title="Scan set"
        note="bars scaled to the scan set; amber dashed = no result (unknown)"
        steps={scan}
        missing={missing}
      />
      <section className="flex flex-col gap-3 border-t border-border pt-4" aria-label="Findings">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h3 className="eyebrow">Findings</h3>
          <span className="text-xs text-fg-subtle">a count of findings, not sources: own scale</span>
        </div>
        <div className="grid grid-cols-[minmax(130px,190px)_minmax(0,1fr)_260px] items-center gap-4">
          <Label text="Scanner findings" description={findings.description} />
          <div className="relative h-7 min-w-0 rounded-sm bg-surface-2">
            {isAvailable(findings.value) ? (
              <div className="h-full w-full rounded-sm border border-accent/60 bg-accent/30" />
            ) : null}
          </div>
          <div className="flex items-baseline justify-end gap-2 text-right">
            {isAvailable(findings.value) ? (
              <>
                <span className="tabular text-lg font-semibold text-fg">{formatInt(findings.value)}</span>
                <span className="tabular max-w-[180px] text-sm leading-5 text-fg-subtle">
                  {perSource !== null ? `${formatInt(Math.round(perSource))} per source with findings (mean)` : ""}
                </span>
              </>
            ) : (
              <NotAvailable missing={missing} />
            )}
          </div>
        </div>
        <p className="text-sm text-fg-muted">
          A finding is a scanner warning, not a result. None of these is verified by this count.
        </p>
      </section>
    </div>
  );
}
