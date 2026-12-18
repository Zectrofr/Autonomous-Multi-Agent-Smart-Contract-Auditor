import type * as React from "react";
import { NotAvailable } from "@/components";
import { cn } from "@/lib/utils";

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const KNOWN = new Set(["op", "to", "function", "args", "value_wei", "source", "contract", "from", "sender", "actor"]);

function text(v: unknown): string | null {
  if (typeof v === "string" && v.length) return v;
  if (typeof v === "number" && Number.isFinite(v)) return String(v);
  return null;
}

/** An argument; `$name` placeholders (resolved by the verifier at run time) are shown as chips. */
function Arg({ v }: { v: unknown }) {
  if (typeof v === "string" && v.startsWith("$")) {
    const isActor = v === "$actor";
    return (
      <span
        title={isActor ? "actor placeholder, resolved by the verifier at run time" : "placeholder, resolved by the verifier at run time"}
        className={cn(
          "inline-flex items-center rounded-sm border px-1.5 font-mono text-xs leading-5",
          isActor ? "border-accent/50 bg-accent/10 text-accent" : "border-border-strong bg-surface-2 text-fg-muted",
        )}
      >
        {v}
      </span>
    );
  }
  return <code className="break-all font-mono text-xs text-fg-muted">{JSON.stringify(v)}</code>;
}

function Args({ args }: { args: unknown }) {
  if (!Array.isArray(args)) return <span className="text-xs italic text-fg-subtle">args not recorded</span>;
  if (!args.length) return <span className="font-mono text-xs text-fg-subtle">()</span>;
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      <span className="font-mono text-xs text-fg-subtle">(</span>
      {args.map((a, i) => (
        <span key={i} className="inline-flex items-center gap-1">
          <Arg v={a} />
          {i < args.length - 1 ? <span className="font-mono text-xs text-fg-subtle">,</span> : null}
        </span>
      ))}
      <span className="font-mono text-xs text-fg-subtle">)</span>
    </span>
  );
}

/**
 * The proposed check sequence as a numbered step timeline: actor (sender) / call / value per step.
 * Only recorded fields are shown; a missing field reads "not recorded".
 */
export function StepTimeline({ steps, actorNote }: { steps: unknown[]; actorNote?: React.ReactNode }) {
  if (!steps.length)
    return <NotAvailable label="no check sequence recorded" />;
  return (
    <div className="flex min-w-0 flex-col gap-3">
      {actorNote ? <div className="text-sm text-fg-muted">{actorNote}</div> : null}
      <ol className="relative flex min-w-0 flex-col" aria-label="Check sequence steps">
        {steps.map((s, i) => {
          const o = isObj(s) ? s : {};
          const op = text(o.op);
          const sender = text(o.from) ?? text(o.sender) ?? text(o.actor);
          const value = text(o.value_wei);
          const extra = Object.entries(o).filter(([k]) => !KNOWN.has(k));
          const lastStep = i === steps.length - 1;
          return (
            <li key={i} className="relative grid min-w-0 grid-cols-[32px_minmax(0,1fr)] gap-x-3 break-inside-avoid">
              {!lastStep ? <span aria-hidden className="absolute bottom-0 left-[15px] top-8 w-px bg-border-strong" /> : null}
              <span className="z-[1] flex h-8 w-8 items-center justify-center rounded-full border border-accent/50 bg-surface text-sm font-semibold tabular text-accent">
                {i + 1}
              </span>
              <div className={cn("flex min-w-0 flex-col gap-1.5 rounded-md border border-border bg-surface-2/40 px-3 py-2", !lastStep && "mb-3")}>
                <div className="flex min-w-0 flex-wrap items-center gap-2">
                  <span className="rounded-sm bg-surface-3 px-1.5 font-mono text-xs font-semibold uppercase tracking-[0.04em] text-fg">
                    {op ?? "op not recorded"}
                  </span>
                  {op === "deploy" || (!text(o.to) && (text(o.contract) || text(o.source))) ? (
                    <span className="min-w-0 break-all font-mono text-sm text-fg">
                      {text(o.contract) ?? "contract not recorded"}
                      {text(o.source) ? <span className="text-fg-subtle"> from {text(o.source)}</span> : null}
                    </span>
                  ) : (
                    <span className="min-w-0 break-all font-mono text-sm text-fg">
                      {text(o.to) ? <Arg v={o.to} /> : <span className="italic text-fg-subtle">target not recorded</span>}
                      <span className="text-fg-subtle"> . </span>
                      {text(o.function) ?? <span className="italic text-fg-subtle">function not recorded</span>}
                    </span>
                  )}
                </div>
                <dl className="grid min-w-0 grid-cols-[88px_minmax(0,1fr)] items-baseline gap-x-3 gap-y-1 text-sm">
                  <dt className="text-xs text-fg-subtle">Arguments</dt>
                  <dd className="min-w-0">
                    <Args args={o.args} />
                  </dd>
                  <dt className="text-xs text-fg-subtle">Sender</dt>
                  <dd className="min-w-0">
                    {sender ? <Arg v={sender} /> : <span className="text-xs italic text-fg-subtle">not recorded in the step</span>}
                  </dd>
                  <dt className="text-xs text-fg-subtle">Value</dt>
                  <dd className="min-w-0 font-mono text-xs text-fg">
                    {value !== null ? `${value} wei` : <span className="italic text-fg-subtle">not recorded</span>}
                  </dd>
                  {extra.length ? (
                    <>
                      <dt className="text-xs text-fg-subtle">Other fields</dt>
                      <dd className="min-w-0 break-all font-mono text-xs text-fg-muted">
                        {extra.map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`).join(" · ")}
                      </dd>
                    </>
                  ) : null}
                </dl>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
