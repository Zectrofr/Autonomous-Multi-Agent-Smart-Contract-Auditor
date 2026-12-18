/**
 * Animated pipeline diagram: Scan -> Rank -> Check sequence -> Verify -> Registry -> Learn,
 * with a pulse flowing along the connectors and a feedback arc from Learn back to Rank.
 * Under reduced motion the pulse and dash animation are not rendered.
 */
import type * as React from "react";
import { motion, useReducedMotion } from "framer-motion";
import { cn } from "@/lib/utils";

export interface PipelineNode {
  id: string;
  title: string;
  caption: React.ReactNode;
  icon: React.ComponentType<{ className?: string }>;
  /** Live figure under the node (already formatted), or null for none. */
  value?: React.ReactNode;
  valueLabel?: string;
  /** Extra line under the value (e.g. a full model id or run id). */
  detail?: React.ReactNode;
  /** File the value was read from (tooltip via title attribute). */
  source?: string | null;
}

const GAP = 28; // px between nodes; the connector spans it

function Connector({ index, reduce }: { index: number; reduce: boolean }) {
  return (
    <div aria-hidden className="pointer-events-none absolute left-full top-[30px] z-0 h-3 2xl:top-[34px]" style={{ width: GAP }}>
      <svg width={GAP} height={12} viewBox={`0 0 ${GAP} 12`} className="overflow-visible">
        <line x1={2} y1={6} x2={GAP - 6} y2={6} stroke="rgb(var(--border-strong))" strokeWidth={2} />
        <path d={`M ${GAP - 8} 2 L ${GAP - 2} 6 L ${GAP - 8} 10`} fill="none" stroke="rgb(var(--border-strong))" strokeWidth={2} />
        {reduce ? null : (
          <motion.circle
            cy={6}
            r={3.5}
            fill="rgb(var(--accent))"
            initial={{ cx: 2, opacity: 0 }}
            animate={{ cx: [2, GAP - 6], opacity: [0, 1, 1, 0] }}
            transition={{ duration: 0.7, ease: "easeInOut", repeat: Infinity, repeatDelay: 3.5, delay: index * 0.7 }}
            style={{ filter: "drop-shadow(0 0 4px rgb(var(--accent)))" }}
          />
        )}
      </svg>
    </div>
  );
}

function NodeCard({ node, index, reduce, last }: { node: PipelineNode; index: number; reduce: boolean; last: boolean }) {
  const Icon = node.icon;
  return (
    <li className="relative flex min-w-0 flex-col">
      <motion.div
        className="relative z-10 flex h-full min-w-0 flex-col gap-3 rounded-card border border-border bg-surface-2/70 px-2.5 py-4 2xl:px-4"
        initial={reduce ? false : { opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35, delay: 0.06 * index }}
      >
        <div className="flex flex-col gap-2 2xl:flex-row 2xl:items-center 2xl:gap-3">
          <div className="relative flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-accent/10 ring-1 ring-accent/40">
            {reduce ? null : (
              <motion.span
                aria-hidden
                className="absolute inset-0 rounded-md ring-2 ring-accent/60"
                initial={{ opacity: 0 }}
                animate={{ opacity: [0, 0.9, 0] }}
                transition={{ duration: 0.9, repeat: Infinity, repeatDelay: 3.3, delay: index * 0.7 + 0.5 }}
              />
            )}
            <Icon className="h-5 w-5 text-accent" />
          </div>
          <div className="min-w-0">
            <div className="text-xs font-semibold uppercase tracking-[0.08em] text-fg-subtle">Step {index + 1}</div>
            <div className="text-base font-semibold leading-tight text-fg">{node.title}</div>
          </div>
        </div>
        <p className="text-sm leading-5 text-fg-muted">{node.caption}</p>
        <div className="mt-auto min-h-[44px] border-t border-border pt-2" title={node.source ?? undefined}>
          {node.value !== undefined && node.value !== null ? (
            <>
              <div className="break-words font-mono text-sm font-semibold text-fg tabular">{node.value}</div>
              {node.valueLabel ? <div className="text-xs text-fg-muted">{node.valueLabel}</div> : null}
              {node.detail ? <div className="mt-1 text-[11px] leading-4 text-fg-subtle 2xl:text-xs">{node.detail}</div> : null}
            </>
          ) : (
            <div className="text-xs text-fg-subtle">{node.valueLabel ?? "per run"}</div>
          )}
        </div>
      </motion.div>
      {last ? null : <Connector index={index} reduce={reduce} />}
    </li>
  );
}

/** Feedback arc from the last node back to the second (Learn -> Rank). */
function FeedbackArc({ count, reduce, label }: { count: number; reduce: boolean; label: string }) {
  // The arc spans columns 2..count; inset by half a column on each side to hit the node centres.
  const inset = `calc((100% - ${(count - 2) * GAP}px) / ${2 * (count - 1)})`;
  return (
    <div
      aria-hidden
      className="relative h-12"
      style={{ gridColumn: `2 / ${count + 1}` }}
    >
      <div className="absolute inset-y-0" style={{ left: inset, right: inset }}>
        <svg className="h-full w-full overflow-visible" viewBox="0 0 100 40" preserveAspectRatio="none">
          <motion.path
            d="M 100 0 L 100 28 L 0 28 L 0 0"
            fill="none"
            stroke="rgb(var(--accent) / 0.55)"
            strokeWidth={1.5}
            vectorEffect="non-scaling-stroke"
            strokeDasharray="6 6"
            initial={{ strokeDashoffset: 0 }}
            animate={reduce ? undefined : { strokeDashoffset: [0, -48] }}
            transition={reduce ? undefined : { duration: 2.4, ease: "linear", repeat: Infinity }}
          />
        </svg>
        {/* arrow head into the Rank node */}
        <svg className="absolute -left-[6px] -top-[2px]" width={12} height={10} viewBox="0 0 12 10">
          <path d="M 1 9 L 6 2 L 11 9" fill="none" stroke="rgb(var(--accent) / 0.7)" strokeWidth={1.5} />
        </svg>
        <div className="absolute left-1/2 top-[22px] -translate-x-1/2 whitespace-nowrap rounded-sm bg-bg px-2 text-xs font-medium text-fg-muted">
          {label}
        </div>
      </div>
    </div>
  );
}

export function PipelineDiagram({
  nodes,
  feedbackLabel,
  className,
}: {
  nodes: PipelineNode[];
  feedbackLabel?: string;
  className?: string;
}) {
  const reduce = !!useReducedMotion();
  const n = nodes.length;
  return (
    <div className={cn("min-w-0", className)}>
      <ol
        className="grid"
        style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))`, columnGap: GAP }}
        aria-label="Pipeline stages"
      >
        {nodes.map((node, i) => (
          <NodeCard key={node.id} node={node} index={i} reduce={reduce} last={i === n - 1} />
        ))}
      </ol>
      {feedbackLabel && n > 2 ? (
        <div className="grid" style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))`, columnGap: GAP }}>
          <FeedbackArc count={n} reduce={reduce} label={feedbackLabel} />
        </div>
      ) : null}
    </div>
  );
}
