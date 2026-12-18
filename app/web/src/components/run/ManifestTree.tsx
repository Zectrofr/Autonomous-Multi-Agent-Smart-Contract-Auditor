import * as React from "react";
import { ChevronRight, ChevronsDownUp, ChevronsUpDown } from "lucide-react";
import { CopyButton } from "@/components";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { isHashLike } from "./PrintHash";

/**
 * Collapsible tree for an evidence manifest. Values that carry a 64-hex digest get a copy button.
 * Collapsed branches stay in the DOM (hidden with CSS) so the print stylesheet can show the whole manifest.
 */
export function ManifestTree({
  data,
  rootLabel = "manifest",
  expandDepth = 1,
  maxHeight = 520,
  forceOpen = false,
}: {
  data: unknown;
  rootLabel?: string;
  expandDepth?: number;
  maxHeight?: number | string;
  /** Expand every branch (print). */
  forceOpen?: boolean;
}) {
  // generation counter: bumping it re-mounts the nodes with a new default depth (expand / collapse all)
  const [mode, setMode] = React.useState<{ depth: number; gen: number }>({ depth: expandDepth, gen: 0 });
  const text = React.useMemo(() => {
    try {
      return JSON.stringify(data, null, 2);
    } catch {
      return String(data);
    }
  }, [data]);
  const hashCount = React.useMemo(() => countHashes(data), [data]);
  return (
    <div className="manifest-tree flex min-w-0 flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2 print:hidden">
        <Button variant="outline" size="sm" onClick={() => setMode((m) => ({ depth: 99, gen: m.gen + 1 }))}>
          <ChevronsUpDown aria-hidden /> Expand all
        </Button>
        <Button variant="outline" size="sm" onClick={() => setMode((m) => ({ depth: 1, gen: m.gen + 1 }))}>
          <ChevronsDownUp aria-hidden /> Collapse
        </Button>
        <span className="text-xs text-fg-subtle">
          {hashCount} {hashCount === 1 ? "digest" : "digests"} with a copy button
        </span>
        <span className="ml-auto inline-flex items-center gap-1 text-xs text-fg-subtle">
          Copy JSON <CopyButton value={text} label="Copy manifest JSON" />
        </span>
      </div>
      <div
        className="overflow-auto rounded-md border border-border bg-surface-2/60 p-4 font-mono text-[length:calc(13px+var(--fs-bump))] leading-[22px]"
        style={{ maxHeight }}
        role="tree"
        aria-label={`${rootLabel} tree`}
        data-allow-scroll
      >
        <Node key={mode.gen} name={rootLabel} value={data} depth={0} expandDepth={mode.depth} forceOpen={forceOpen} last />
      </div>
    </div>
  );
}

function countHashes(v: unknown): number {
  if (isHashLike(v)) return 1;
  if (v && typeof v === "object") return Object.values(v as Record<string, unknown>).reduce<number>((a, x) => a + countHashes(x), 0);
  return 0;
}

function Scalar({ value }: { value: unknown }) {
  if (value === null) return <span className="mt-null italic text-fg-subtle">null</span>;
  switch (typeof value) {
    case "string":
      return <span className="mt-str break-all text-[#9EE6DA]">&quot;{value}&quot;</span>;
    case "number":
      return <span className="mt-num text-[#C4B5FD]">{String(value)}</span>;
    case "boolean":
      return <span className="mt-bool text-[#93C5FD]">{String(value)}</span>;
    default:
      return <span>{String(value)}</span>;
  }
}

function Node({
  name,
  value,
  depth,
  expandDepth,
  forceOpen,
  last,
}: {
  name?: string;
  value: unknown;
  depth: number;
  expandDepth: number;
  forceOpen: boolean;
  last: boolean;
}) {
  const [open, setOpen] = React.useState(depth < expandDepth);
  const shown = open || forceOpen;
  const key = name !== undefined ? <span className="mt-key text-fg-muted">&quot;{name}&quot;: </span> : null;
  const comma = last ? null : <span className="text-fg-subtle">,</span>;
  if (value === null || typeof value !== "object") {
    return (
      <div role="treeitem" className="flex items-start gap-1 pl-5">
        <span className="min-w-0">
          {key}
          <Scalar value={value} />
          {comma}
        </span>
        {isHashLike(value) ? <CopyButton value={value} label={`Copy ${name ?? "value"}`} className="shrink-0 print:hidden" /> : null}
      </div>
    );
  }
  const isArr = Array.isArray(value);
  const entries: [string, unknown][] = isArr
    ? (value as unknown[]).map((v, i) => [String(i), v])
    : Object.entries(value as Record<string, unknown>);
  const [o, c] = isArr ? ["[", "]"] : ["{", "}"];
  if (!entries.length)
    return (
      <div role="treeitem" className="pl-5">
        {key}
        <span className="text-fg-subtle">
          {o}
          {c}
        </span>
        {comma}
      </div>
    );
  return (
    <div role="treeitem" aria-expanded={shown} data-collapsed={shown ? undefined : "true"} className="mt-branch">
      <button
        type="button"
        onClick={() => setOpen((x) => !x)}
        className="inline-flex items-center rounded-sm text-left hover:bg-surface-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        <ChevronRight className={cn("mr-1 h-4 w-4 shrink-0 text-fg-subtle transition-transform print:hidden", shown && "rotate-90")} aria-hidden />
        {key}
        <span className="text-fg-subtle">{o}</span>
        <span className={cn("mt-summary mx-1 rounded-sm bg-surface-3 px-1.5 text-xs text-fg-subtle print:hidden", shown && "hidden")}>
                    {entries.length} {isArr ? (entries.length === 1 ? "item" : "items") : entries.length === 1 ? "key" : "keys"}
        </span>
        <span className={cn("mt-summary text-fg-subtle print:hidden", shown && "hidden")}>
          {c}
          {comma}
        </span>
      </button>
      {/* children stay mounted; hidden on screen while collapsed, always shown in print */}
      <div className={cn("mt-children", !shown && "hidden print:block")}>
        <div role="group" className="ml-[7px] border-l border-border pl-3">
          {entries.map(([k, v], i) => (
            <Node
              key={k}
              name={isArr ? undefined : k}
              value={v}
              depth={depth + 1}
              expandDepth={expandDepth}
              forceOpen={forceOpen}
              last={i === entries.length - 1}
            />
          ))}
        </div>
        <div className="pl-5 text-fg-subtle">
          {c}
          {comma}
        </div>
      </div>
    </div>
  );
}
