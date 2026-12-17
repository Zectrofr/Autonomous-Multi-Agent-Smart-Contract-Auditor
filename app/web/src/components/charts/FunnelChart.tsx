import { formatInt, formatPct, isAvailable } from "@/lib/format";
import { cn } from "@/lib/utils";
import { NotAvailable } from "../states";
import { SimpleTooltip } from "@/components/ui/tooltip";

export interface FunnelStep {
  label: string;
  value: number | null | undefined;
  /** Tooltip text: what this step counts. */
  description?: string;
  /** Missing path(s) when value is null. */
  missing?: string | string[];
}

export interface FunnelChartProps {
  steps: FunnelStep[];
  format?: (v: number) => string;
  /** Show the share of the first available step next to each bar. Default true. */
  showShare?: boolean;
  /** Also show each step as a percent of the previous step ("of previous"). Default false. */
  stepConversion?: boolean;
  className?: string;
}

/**
 * Horizontal funnel bars (one row per step, accent bars scaled to the largest value).
 * Built with plain elements rather than Recharts so labels never collide at 1366 px.
 * A null step is shown as "not available", never as an empty bar.
 */
export function FunnelChart({ steps, format = formatInt, showShare = true, stepConversion = false, className }: FunnelChartProps) {
  const max = Math.max(0, ...steps.map((s) => (isAvailable(s.value) ? s.value : 0)));
  const base = steps.find((s) => isAvailable(s.value) && s.value > 0)?.value ?? null;
  return (
    <ol className={cn("flex flex-col gap-3", className)} aria-label="Funnel">
      {steps.map((s, i) => {
        const ok = isAvailable(s.value);
        const pct = ok && max > 0 ? Math.max(0.6, (s.value! / max) * 100) : 0;
        const label = (
          <span className={cn("truncate text-sm font-medium text-fg-muted", s.description && "underline decoration-dotted decoration-fg-subtle/60 underline-offset-4")}>
            {s.label}
          </span>
        );
        return (
          <li key={s.label} className="grid grid-cols-[minmax(120px,200px)_1fr_auto] items-center gap-4">
            {s.description ? (
              <SimpleTooltip content={s.description}>
                <span tabIndex={0} className="min-w-0 rounded-sm">
                  {label}
                </span>
              </SimpleTooltip>
            ) : (
              label
            )}
            <div className="relative h-7 min-w-0 rounded-sm bg-surface-2">
              {ok ? (
                <div
                  className="h-full rounded-r-[4px] bg-accent transition-[width] duration-500"
                  style={{ width: `${pct}%`, opacity: 1 - i * 0.08 > 0.45 ? 1 - i * 0.08 : 0.45 }}
                />
              ) : null}
            </div>
            <div className="flex min-w-[150px] items-baseline justify-end gap-2 text-right">
              {ok ? (
                <>
                  <span className="tabular text-lg font-semibold text-fg">{format(s.value!)}</span>
                  {showShare && base ? (
                    <span className="tabular w-14 text-sm text-fg-subtle">{formatPct(s.value! / base)}</span>
                  ) : null}
                  {stepConversion ? (
                    <span className="tabular w-36 text-sm text-fg-subtle">
                      {i === 0
                        ? "first step"
                        : isAvailable(steps[i - 1]?.value) && steps[i - 1]!.value! > 0
                          ? `${formatPct(s.value! / steps[i - 1]!.value!)} of previous`
                          : "previous not available"}
                    </span>
                  ) : null}
                </>
              ) : (
                <NotAvailable missing={s.missing} />
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export type { FunnelStep as FunnelDatum };
export const FunnelBar = FunnelChart;
