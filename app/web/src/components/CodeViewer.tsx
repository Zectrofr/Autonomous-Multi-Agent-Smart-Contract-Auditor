import * as React from "react";
import type { ThemedToken } from "shiki/core";
import { tokenize, type CodeLang } from "@/lib/shiki";
import { cn } from "@/lib/utils";
import { CopyButton } from "./HashChip";

export interface LineRange {
  start: number;
  end: number;
  /** Shown as a small tag on the first line of the range. */
  label?: string;
  /** Stronger emphasis for the active range. */
  active?: boolean;
}

export interface CodeViewerProps {
  code: string;
  lang?: CodeLang;
  /** 1-based inclusive line ranges to highlight with the accent bar. */
  highlights?: LineRange[];
  /** Scroll the first (or the active) highlight into view when highlights change. Default true. */
  scrollToHighlight?: boolean;
  /** Max height of the scroll area (px or CSS). Default 560. */
  maxHeight?: number | string;
  /** File name / path shown in the header strip. */
  filename?: string;
  /** Number of the first line (default 1). */
  startLine?: number;
  className?: string;
  /** Called when a line number is clicked. */
  onLineClick?: (line: number) => void;
}

/** Shiki-highlighted code with line numbers and accent-barred highlighted ranges. */
export function CodeViewer({
  code,
  lang = "solidity",
  highlights = [],
  scrollToHighlight = true,
  maxHeight = 560,
  filename,
  startLine = 1,
  className,
  onLineClick,
}: CodeViewerProps) {
  const [tokens, setTokens] = React.useState<ThemedToken[][] | null>(null);
  const scrollRef = React.useRef<HTMLDivElement>(null);
  const lines = React.useMemo(() => code.replace(/\r\n/g, "\n").split("\n"), [code]);

  React.useEffect(() => {
    let alive = true;
    setTokens(null);
    tokenize(code.replace(/\r\n/g, "\n"), lang)
      .then((t) => alive && setTokens(t))
      .catch(() => alive && setTokens(null));
    return () => {
      alive = false;
    };
  }, [code, lang]);

  const lineInfo = React.useMemo(() => {
    const m = new Map<number, { active: boolean; label?: string; first: boolean }>();
    for (const h of highlights) {
      for (let n = h.start; n <= h.end; n++) {
        const prev = m.get(n);
        m.set(n, {
          active: (prev?.active ?? false) || !!h.active,
          label: n === h.start ? h.label ?? prev?.label : prev?.label,
          first: n === h.start || (prev?.first ?? false),
        });
      }
    }
    return m;
  }, [highlights]);

  const target = React.useMemo(() => {
    const act = highlights.find((h) => h.active);
    return (act ?? highlights[0])?.start ?? null;
  }, [highlights]);

  React.useEffect(() => {
    if (!scrollToHighlight || target === null) return;
    const box = scrollRef.current;
    const el = box?.querySelector<HTMLElement>(`[data-line="${target}"]`);
    if (box && el) {
      const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      box.scrollTo({ top: Math.max(0, el.offsetTop - 72), behavior: reduce ? "auto" : "smooth" });
    }
  }, [target, scrollToHighlight, tokens]);

  const gutterCh = String(startLine + lines.length - 1).length;

  return (
    <div className={cn("code-viewer overflow-hidden rounded-md border border-border bg-[#0D1117]", className)}>
      {filename ? (
        <div className="flex items-center justify-between gap-2 border-b border-border bg-surface-2 px-4 py-2">
          <code className="truncate font-mono text-sm text-fg-muted">{filename}</code>
          <CopyButton value={code} label="Copy source" />
        </div>
      ) : null}
      <div
        ref={scrollRef}
        data-allow-scroll
        className="relative overflow-auto py-2 font-mono text-[length:calc(13.5px+var(--fs-bump))] leading-[22px]"
        style={{ maxHeight }}
        tabIndex={0}
        aria-label={filename ? `Source of ${filename}` : "Source code"}
      >
        <div className="min-w-max">
          {lines.map((text, i) => {
            const n = startLine + i;
            const info = lineInfo.get(n);
            const toks = tokens?.[i];
            return (
              <div
                key={i}
                data-line={n}
                className={cn(
                  "relative flex",
                  info && (info.active ? "bg-accent/[0.14]" : "bg-accent/[0.07]"),
                )}
              >
                {info ? (
                  <span aria-hidden className={cn("absolute inset-y-0 left-0 w-[3px]", info.active ? "bg-accent" : "bg-accent/60")} />
                ) : null}
                <button
                  type="button"
                  tabIndex={-1}
                  onClick={onLineClick ? () => onLineClick(n) : undefined}
                  className={cn(
                    "sticky left-0 z-[1] shrink-0 select-none border-r border-border/60 bg-[#0D1117] pl-4 pr-3 text-right tabular",
                    info ? "text-accent" : "text-fg-subtle/70",
                    !onLineClick && "cursor-default",
                  )}
                  style={{ width: `calc(${gutterCh}ch + 28px)` }}
                  aria-hidden
                >
                  {n}
                </button>
                <span className="line whitespace-pre pl-4 text-[#E6EDF3]">
                  {toks
                    ? toks.map((t, j) => (
                        <span
                          key={j}
                          style={{
                            color: t.color,
                            fontStyle: t.fontStyle && t.fontStyle & 1 ? "italic" : undefined,
                            fontWeight: t.fontStyle && t.fontStyle & 2 ? 600 : undefined,
                          }}
                        >
                          {t.content}
                        </span>
                      ))
                    : text || " "}
                  {info?.label && info.first ? (
                    <span className="ml-4 inline-flex rounded-sm bg-accent/20 px-1.5 font-sans text-xs font-semibold text-accent">
                      {info.label}
                    </span>
                  ) : null}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
