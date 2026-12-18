import * as React from "react";
import { ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { CopyButton } from "./HashChip";
import { usePrintMode } from "./run/usePrintMode";

/** True while printing: every node is expanded so the full evidence (hashes included) is on paper. */
const PrintingContext = React.createContext(false);

export interface JsonViewerProps {
  data: unknown;
  /** Levels expanded initially (default 2). */
  expandDepth?: number;
  /** Optional root label. */
  rootLabel?: string;
  maxHeight?: number | string;
  className?: string;
  /** Show a copy-all button. Default true. */
  copyable?: boolean;
}

/** Collapsible JSON tree in monospace. */
export function JsonViewer({ data, expandDepth = 2, rootLabel, maxHeight = 520, className, copyable = true }: JsonViewerProps) {
  const printing = usePrintMode();
  const text = React.useMemo(() => {
    try {
      return JSON.stringify(data, null, 2);
    } catch {
      return String(data);
    }
  }, [data]);
  return (
    <div className={cn("relative rounded-md border border-border bg-surface-2/60", className)}>
      {copyable ? (
        <div className="absolute right-2 top-2 z-[1]">
          <CopyButton value={text} label="Copy JSON" />
        </div>
      ) : null}
      <div
        className="overflow-auto p-4 font-mono text-[length:calc(13.5px+var(--fs-bump))] leading-[22px] print:!max-h-none print:overflow-visible"
        style={{ maxHeight }}
        role="tree"
      >
        <PrintingContext.Provider value={printing}>
          <Node name={rootLabel} value={data} depth={0} expandDepth={expandDepth} last />
        </PrintingContext.Provider>
      </div>
    </div>
  );
}

function Scalar({ value }: { value: unknown }) {
  if (value === null) return <span className="italic text-fg-subtle">null</span>;
  switch (typeof value) {
    case "string":
      return <span className="break-all text-[#9EE6DA]">&quot;{value}&quot;</span>;
    case "number":
      return <span className="text-[#C4B5FD]">{String(value)}</span>;
    case "boolean":
      return <span className="text-[#93C5FD]">{String(value)}</span>;
    case "undefined":
      return <span className="italic text-fg-subtle">undefined</span>;
    default:
      return <span>{String(value)}</span>;
  }
}

function Node({
  name,
  value,
  depth,
  expandDepth,
  last,
}: {
  name?: string;
  value: unknown;
  depth: number;
  expandDepth: number;
  last: boolean;
}) {
  const isObj = value !== null && typeof value === "object";
  const [ownOpen, setOpen] = React.useState(depth < expandDepth);
  const printing = React.useContext(PrintingContext);
  const open = ownOpen || printing;
  const key = name !== undefined ? <span className="text-fg-muted">&quot;{name}&quot;: </span> : null;
  const comma = last ? null : <span className="text-fg-subtle">,</span>;

  if (!isObj) {
    return (
      <div role="treeitem" className="pl-5">
        {key}
        <Scalar value={value} />
        {comma}
      </div>
    );
  }
  const isArr = Array.isArray(value);
  const entries: [string, unknown][] = isArr
    ? (value as unknown[]).map((v, i) => [String(i), v])
    : Object.entries(value as Record<string, unknown>);
  const [o, c] = isArr ? ["[", "]"] : ["{", "}"];

  if (entries.length === 0) {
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
  }

  return (
    <div role="treeitem" aria-expanded={open}>
      <button
        type="button"
        onClick={() => setOpen((x) => !x)}
        className="group inline-flex items-center rounded-sm text-left hover:bg-surface-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        <ChevronRight className={cn("mr-1 h-4 w-4 shrink-0 text-fg-subtle transition-transform", open && "rotate-90")} aria-hidden />
        {key}
        <span className="text-fg-subtle">{o}</span>
        {!open ? (
          <span className="mx-1 rounded-sm bg-surface-3 px-1.5 text-xs text-fg-subtle">
            {entries.length} {isArr ? (entries.length === 1 ? "item" : "items") : entries.length === 1 ? "key" : "keys"}
          </span>
        ) : null}
        {!open ? <span className="text-fg-subtle">{c}</span> : null}
        {!open ? comma : null}
      </button>
      {open ? (
        <>
          <div role="group" className="ml-[7px] border-l border-border pl-3">
            {entries.map(([k, v], i) => (
              <Node
                key={k}
                name={isArr ? undefined : k}
                value={v}
                depth={depth + 1}
                expandDepth={expandDepth}
                last={i === entries.length - 1}
              />
            ))}
          </div>
          <div className="pl-5 text-fg-subtle">
            {c}
            {comma}
          </div>
        </>
      ) : null}
    </div>
  );
}
