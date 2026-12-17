import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatInterval, formatScore } from "@/lib/format";
import { axisProps, chartColors, gridProps } from "./theme";
import { ChartTooltipBox } from "./ChartTooltip";

export interface IntervalDatum {
  label: string;
  mean: number | null;
  lo?: number | null;
  hi?: number | null;
  n?: number | null;
  /** Neutral colour (baselines) instead of the accent. */
  muted?: boolean;
}

export interface IntervalPlotProps {
  data: IntervalDatum[];
  /** Value domain, default [0, 1] (PR-AUC). */
  domain?: [number, number];
  height?: number;
  format?: (v: number) => string;
  valueLabel?: string;
  /** Optional reference line (e.g. a baseline mean). */
  reference?: { value: number; label: string } | null;
  labelWidth?: number;
  ariaLabel?: string;
}

interface Row extends IntervalDatum {
  range: [number, number];
}

/** Draws the whisker (lo..hi) with caps and the mean dot, inside the bar's pixel box. */
function IntervalShape(props: any) {
  const { x, y, width, height, payload } = props as {
    x: number;
    y: number;
    width: number;
    height: number;
    payload: Row;
  };
  if (![x, y, width, height].every(Number.isFinite)) return null;
  const color = payload.muted ? chartColors.neutralLight : chartColors.accent;
  const cy = y + height / 2;
  const [lo, hi] = payload.range;
  const mean = payload.mean as number;
  const mx = hi > lo ? x + ((mean - lo) / (hi - lo)) * width : x;
  const hasCI = hi > lo;
  return (
    <g>
      {hasCI ? (
        <>
          <line x1={x} x2={x + width} y1={cy} y2={cy} stroke={color} strokeWidth={2} strokeLinecap="round" />
          <line x1={x} x2={x} y1={cy - 6} y2={cy + 6} stroke={color} strokeWidth={2} strokeLinecap="round" />
          <line x1={x + width} x2={x + width} y1={cy - 6} y2={cy + 6} stroke={color} strokeWidth={2} strokeLinecap="round" />
        </>
      ) : null}
      <circle cx={mx} cy={cy} r={6} fill={color} stroke={chartColors.surface} strokeWidth={2} />
    </g>
  );
}

/**
 * Dot + 95% interval plot (one row per arm). Rows without a mean are left out of the
 * plot; render them separately as "not available".
 */
export function IntervalPlot({
  data,
  domain = [0, 1],
  height,
  format = formatScore,
  valueLabel = "PR-AUC",
  reference,
  labelWidth = 170,
  ariaLabel,
}: IntervalPlotProps) {
  const rows: Row[] = data
    .filter((d) => typeof d.mean === "number" && Number.isFinite(d.mean))
    .map((d) => {
      const m = d.mean as number;
      const lo = typeof d.lo === "number" && Number.isFinite(d.lo) ? d.lo : m;
      const hi = typeof d.hi === "number" && Number.isFinite(d.hi) ? d.hi : m;
      return { ...d, range: [Math.min(lo, m), Math.max(hi, m)] as [number, number] };
    });
  const h = height ?? Math.max(140, rows.length * 52 + 48);
  return (
    <div role="img" aria-label={ariaLabel ?? `${valueLabel} with 95% intervals`} style={{ height: h }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} layout="vertical" margin={{ top: 8, right: 24, bottom: 4, left: 4 }} barCategoryGap="30%">
          <CartesianGrid {...gridProps} vertical horizontal={false} />
          <XAxis type="number" domain={domain} {...axisProps} tickFormatter={(v: number) => format(v)} />
          <YAxis type="category" dataKey="label" width={labelWidth} {...axisProps} axisLine={false} />
          {reference ? (
            <ReferenceLine
              x={reference.value}
              stroke={chartColors.neutral}
              strokeDasharray="4 4"
              label={{ value: reference.label, position: "top", fill: chartColors.axis, fontSize: 12 }}
            />
          ) : null}
          <Tooltip
            cursor={{ fill: chartColors.cursor }}
            content={(p: any) => {
              if (!p?.active || !p.payload?.length) return null;
              const d = p.payload[0].payload as Row;
              const hasCI = typeof d.lo === "number" && typeof d.hi === "number";
              return (
                <ChartTooltipBox
                  title={d.label}
                  rows={[
                    { label: `${valueLabel} mean`, value: format(d.mean as number) },
                    { label: "95% interval", value: hasCI ? formatInterval([d.lo as number, d.hi as number]) : "not available" },
                    ...(typeof d.n === "number" ? [{ label: "Seeds", value: String(d.n) }] : []),
                  ]}
                />
              );
            }}
          />
          <Bar dataKey="range" shape={IntervalShape} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
