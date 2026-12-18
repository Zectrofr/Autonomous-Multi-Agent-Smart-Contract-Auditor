/**
 * Summary card of the contract chosen on the Audit page (file, pasted source or demo fixture),
 * with the inline checks that run before any request.
 */
import type * as React from "react";
import { FileCode2, TriangleAlert } from "lucide-react";
import { HashChip, NotAvailable } from "@/components";
import type { DemoContract } from "@/lib/api";
import { formatInt } from "@/lib/format";
import { earlierRunNote, rerunLine } from "@/lib/run";
import { cn } from "@/lib/utils";
import { formatKb, type SourceCheck } from "./validation";

function Row({ label, children, className }: { label: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex min-w-0 flex-col", className)}>
      <dt className="text-xs text-fg-subtle">{label}</dt>
      <dd className="min-w-0 break-words text-sm text-fg">{children}</dd>
    </div>
  );
}

/** Inline problems (block the run) and notes (do not). */
export function SourceIssues({ check }: { check: SourceCheck | null }) {
  if (!check || (!check.errors.length && !check.warnings.length)) return null;
  return (
    <div className="flex flex-col gap-1" data-testid="source-issues">
      {check.errors.map((e) => (
        <p key={e} role="alert" className="flex items-start gap-2 text-sm text-unknown-fg">
          <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          {e}
        </p>
      ))}
      {check.warnings.map((w) => (
        <p key={w} className="text-sm text-fg-subtle">
          {w}
        </p>
      ))}
    </div>
  );
}

export function ContractSummary(
  props:
    | { kind: "source"; name: string; check: SourceCheck }
    | { kind: "demo"; demo: DemoContract }
    | { kind: "none"; reason: string },
) {
  return (
    <section
      aria-label="Selected contract"
      data-testid="contract-summary"
      className={cn(
        "flex flex-col gap-3 rounded-md border px-4 py-3",
        props.kind === "source" && props.check.errors.length ? "border-dashed border-unknown/60 bg-unknown/5" : "border-border bg-surface-2/50",
      )}
    >
      <div className="flex min-w-0 items-center gap-2">
        <FileCode2 className="h-4 w-4 shrink-0 text-fg-subtle" aria-hidden />
        <span className="eyebrow">Selected contract</span>
      </div>
      {props.kind === "none" ? (
        <p className="text-sm text-fg-muted">{props.reason}</p>
      ) : props.kind === "source" ? (
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
          <Row className="col-span-2" label="File name">
              <span className="font-mono">{props.name || <NotAvailable label="no name" />}</span>
            </Row>
          <Row label="Size">
            <span className="tabular">{formatKb(props.check.bytes)}</span>
          </Row>
          <Row label="Lines">
            <span className="tabular">{formatInt(props.check.lines)}</span>
          </Row>
          <Row className="col-span-2" label="Compiler pragma">
              {props.check.pragma ? (
                <code className="break-all font-mono text-sm text-fg" data-testid="detected-pragma">
                  {props.check.pragma}
                </code>
              ) : (
                <span className="text-fg-subtle">not found in the source</span>
              )}
            </Row>
          <Row className="col-span-2" label="Run path">
              <span className="text-fg-muted">
                New source: written to the run&apos;s input folder; check sequences come from generated recipes.
              </span>
            </Row>
        </dl>
      ) : (
        <DemoSummary d={props.demo} />
      )}
    </section>
  );
}

function DemoSummary({ d }: { d: DemoContract }) {
  const line = rerunLine(d);
  const earlier = earlierRunNote(d);
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
      <Row className="col-span-2" label="Contract">
          <span className="font-semibold">{d.label}</span>
          {d.class ? <span className="ml-2 rounded-sm bg-surface-3 px-1.5 text-xs text-fg-muted">{d.class}</span> : null}
        </Row>
      <Row className="col-span-2" label="Path">
          <span className="break-all font-mono text-xs">{d.path}</span>
        </Row>
      <Row label="Size">
        {typeof d.bytes === "number" ? <span className="tabular">{formatKb(d.bytes)}</span> : <NotAvailable />}
      </Row>
      <Row label="sha256">{d.sha256 ? <HashChip value={d.sha256} /> : <NotAvailable />}</Row>
      {d.description ? (
        <Row className="col-span-2" label="Description">
            <span className="text-fg-muted">{d.description}</span>
          </Row>
      ) : null}
      <Row className="col-span-2" label="Run path">
          <span className="text-fg-muted">
            {d.case_id
              ? `Case fixture ${d.case_id}${d.review_status ? ` (${d.review_status})` : ""}: the matching case recipe is used.`
              : "No case recipe: check sequences come from generated recipes."}
          </span>
        </Row>
      {line || earlier ? (
        <Row className="col-span-2" label="Reference trigger">
          <span className="flex flex-col gap-0.5 text-xs text-fg-subtle">
            {line ? <span>{line}</span> : null}
            {earlier ? <span>{earlier}</span> : null}
          </span>
        </Row>
      ) : null}
    </dl>
  );
}
