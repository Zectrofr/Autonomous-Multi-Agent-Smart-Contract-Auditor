import * as React from "react";
import { FileText } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { formatInt, formatMs, formatPct, formatScore, isAvailable } from "@/lib/format";
import { cn } from "@/lib/utils";
import { NotAvailable } from "./states";

export type KpiFormat = "int" | "pct" | "score" | "ms" | ((v: number) => string);

export interface KpiCardProps {
  label: string;
  /** Numbers are formatted with `format`; strings are shown verbatim; null / undefined shows "not available". */
  value: number | string | null | undefined;
  format?: KpiFormat;
  /** Unit after the value, e.g. "contracts", "cases". */
  unit?: string;
  /** Secondary line under the value (context, ratio, CI). */
  sub?: React.ReactNode;
  /** File path(s) the value was read from; shown in a tooltip. */
  source?: string | string[];
  /** Path(s) reported missing by the API for this value. */
  missing?: string | string[];
  loading?: boolean;
  icon?: React.ComponentType<{ className?: string }>;
  /** Emphasise with the accent (use for at most one card per row). */
  emphasis?: boolean;
  className?: string;
}

function fmt(v: number, f: KpiFormat): string {
  if (typeof f === "function") return f(v);
  switch (f) {
    case "pct":
      return formatPct(v);
    case "score":
      return formatScore(v);
    case "ms":
      return formatMs(v);
    default:
      return formatInt(v);
  }
}

export function KpiCard({
  label,
  value,
  format = "int",
  unit,
  sub,
  source,
  missing,
  loading,
  icon: Icon,
  emphasis,
  className,
}: KpiCardProps) {
  const sources = source ? (Array.isArray(source) ? source : [source]) : [];
  const available = typeof value === "string" ? value.length > 0 : isAvailable(value);
  const display = typeof value === "number" && available ? fmt(value, format) : typeof value === "string" ? value : null;

  return (
    <div
      className={cn(
        "relative flex min-w-0 flex-col gap-2 overflow-hidden rounded-card border bg-surface px-5 py-4 shadow-card",
        emphasis ? "border-accent/40" : "border-border",
        className,
      )}
    >
      {emphasis ? (
        <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-accent to-transparent" />
      ) : null}
      <div className="flex items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-2 eyebrow">
          {Icon ? <Icon className="h-4 w-4 shrink-0" aria-hidden /> : null}
          <span className="min-w-0">{label}</span>
        </span>
        {sources.length ? (
          <SimpleTooltip
            content={
              <div className="flex flex-col gap-1">
                <span className="text-xs text-fg-muted">Source</span>
                {sources.map((s) => (
                  <code key={s} className="break-all font-mono text-xs">
                    {s}
                  </code>
                ))}
              </div>
            }
          >
            <button
              type="button"
              aria-label={`Source for ${label}`}
              className="rounded-sm text-fg-subtle hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <FileText className="h-4 w-4" />
            </button>
          </SimpleTooltip>
        ) : null}
      </div>
      {loading ? (
        <>
          <Skeleton className="h-10 w-32" />
          <Skeleton className="h-4 w-40" />
        </>
      ) : available && display !== null ? (
        <>
          <div className="flex min-w-0 items-baseline gap-2">
            <span className={cn("tabular truncate text-kpi", emphasis ? "text-accent" : "text-fg")}>{display}</span>
            {unit ? <span className="truncate text-base font-medium text-fg-muted">{unit}</span> : null}
          </div>
          {sub ? <div className="text-sm text-fg-muted">{sub}</div> : null}
        </>
      ) : (
        <>
          <div className="flex h-11 items-center">
            <NotAvailable missing={missing} className="text-base" />
          </div>
          {sub ? <div className="text-sm text-fg-muted">{sub}</div> : null}
        </>
      )}
    </div>
  );
}

/** Responsive KPI row: 2 columns at 1366 px, up to `cols` at 1920 px. */
export function KpiGrid({
  children,
  cols = 4,
  className,
  ...rest
}: { children: React.ReactNode; cols?: 3 | 4 | 5 | 6; className?: string } & Omit<React.HTMLAttributes<HTMLDivElement>, "children">) {
  const xl = { 3: "2xl:grid-cols-3", 4: "2xl:grid-cols-4", 5: "2xl:grid-cols-5", 6: "2xl:grid-cols-6" }[cols];
  const lg = { 3: "xl:grid-cols-3", 4: "xl:grid-cols-4", 5: "xl:grid-cols-3", 6: "xl:grid-cols-3" }[cols];
  return (
    <div className={cn("grid grid-cols-2 gap-4", lg, xl, className)} {...rest}>
      {children}
    </div>
  );
}
